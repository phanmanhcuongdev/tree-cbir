"""Offline human-reference artifacts; never imported by root/context inference."""

import csv
import json
from datetime import UTC, date, datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
from PIL import Image

SEEN_CALIBRATION_IDS = ("1.jpg", "10.jpg", "100.jpg", "101.jpg", "102.jpg", "103.jpg")
LAYERS = ("root", "tree", "ground", "background", "ignore", "root_review_roi")
EDITOR_VERSION = "human-polygon-reference-v1"


def create_annotation_project(
    repo, destination, image_ids=SEEN_CALIBRATION_IDS, *, selection_ref=None
):
    repo, destination = Path(repo).resolve(), Path(destination).resolve()
    manifest = repo / "outputs/preprocessing/standardization/standardization_manifest.csv"
    source = manifest.read_bytes()
    rows = {
        row["standardized_path"]: row
        for row in csv.DictReader(source.decode("utf-8-sig").splitlines())
    }
    if not image_ids or len(set(image_ids)) != len(image_ids):
        raise ValueError("annotation project requires unique explicit development IDs")
    cases = []
    for image_id in image_ids:
        if image_id not in rows:
            raise ValueError("annotation image is outside the accepted P02 manifest")
        path = (repo / "data/standardized" / image_id).resolve()
        if not path.is_relative_to(repo / "data/standardized"):
            raise ValueError("annotation image escaped the dataset directory")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != rows[image_id]["output_sha256"]:
            raise ValueError("annotation source image checksum mismatch")
        with Image.open(BytesIO(raw)) as image:
            if image.size != (768, 1024) or image.mode != "RGB":
                raise ValueError("annotation source must be canonical RGB")
        cases.append({"image_id": image_id, "sha256": sha256(raw).hexdigest()})
    project = {
        "schema": "task-c-human-annotations-v1",
        "status": "draft",
        "repo_root": str(repo),
        "selection": (
            "explicit_seen_development_only_not_held_out"
            if tuple(image_ids) == SEEN_CALIBRATION_IDS
            else "caller_selected_development_candidates_split_confirmation_pending"
        ),
        "selection_ref": selection_ref,
        "annotation_guide": "task-c-label-guide-proposal-v1",
        "editor_version": EDITOR_VERSION,
        "dataset_manifest_sha256": sha256(source).hexdigest(),
        "cases": cases,
    }
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "project.json").write_text(json.dumps(project, indent=2), encoding="utf-8")
    return destination / "project.json"


def load_annotation_project(path):
    path = Path(path).resolve()
    project = json.loads(path.read_text(encoding="utf-8"))
    if project.get("schema") != "task-c-human-annotations-v1" or not project.get("cases"):
        raise ValueError("invalid human annotation project")
    manifest = (
        Path(project["repo_root"])
        / "outputs/preprocessing/standardization/standardization_manifest.csv"
    )
    if sha256(manifest.read_bytes()).hexdigest() != project["dataset_manifest_sha256"]:
        raise ValueError("accepted dataset manifest changed since project creation")
    identifiers = [row["image_id"] for row in project["cases"]]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("duplicate annotation case identity")
    return project


def annotation_image_bytes(project, image_id):
    case = next((row for row in project["cases"] if row["image_id"] == image_id), None)
    if case is None:
        raise ValueError("image is outside the selected annotation project")
    root = (Path(project["repo_root"]) / "data/standardized").resolve()
    path = (root / image_id).resolve()
    if not path.is_relative_to(root):
        raise ValueError("invalid source image path")
    source = path.read_bytes()
    if sha256(source).hexdigest() != case["sha256"]:
        raise ValueError("source image bytes changed")
    return source


def validate_annotation(data):
    if not isinstance(data, dict) or not isinstance(data.get("metadata"), dict):
        raise ValueError("annotation requires metadata and manual polygons")
    polygons = data.get("polygons", {})
    if not isinstance(polygons, dict) or set(polygons) - set(LAYERS):
        raise ValueError("unexpected annotation layer")
    cleaned = {}
    for layer in LAYERS:
        shapes = polygons.get(layer, [])
        if not isinstance(shapes, list) or len(shapes) > 200:
            raise ValueError("invalid polygon count")
        cleaned[layer] = []
        for shape in shapes:
            points = np.asarray(shape)
            if points.ndim != 2 or points.shape[1] != 2 or not 3 <= len(points) <= 1024:
                raise ValueError("a polygon requires 3 to 1024 x/y points")
            if points.dtype.kind not in "ifu" or not np.isfinite(points).all():
                raise ValueError("polygon coordinates must be finite numbers")
            if np.any(points < 0) or np.any(points[:, 0] > 767) or np.any(points[:, 1] > 1023):
                raise ValueError("polygon coordinate is outside the canonical image")
            rounded = np.floor(points + 0.5).astype(np.int32)
            if len(np.unique(rounded, axis=0)) < 3 or abs(cv2.contourArea(rounded)) == 0:
                raise ValueError("polygon has no supported area")
            cleaned[layer].append(points.tolist())
    return {"metadata": dict(data["metadata"]), "polygons": cleaned}


def _polygon_masks(data):
    masks = {}
    for name, polygons in data["polygons"].items():
        mask = np.zeros((1024, 768), dtype=np.uint8)
        for polygon in polygons:
            cv2.fillPoly(mask, [np.floor(np.asarray(polygon) + 0.5).astype(np.int32)], 1)
        masks[name] = mask.astype(bool)
    return masks


def inspect_annotation(data):
    """Read-only drawing checks, not semantic review, scoring or label correction."""
    data = validate_annotation(data)
    masks = _polygon_masks(data)
    metadata = data["metadata"]
    tree = masks["tree"] | masks["root"]
    conflicts = []
    for names, pixels in (
        (("tree", "ground"), tree & masks["ground"]),
        (("tree", "background"), tree & masks["background"]),
        (("ground", "background"), masks["ground"] & masks["background"]),
    ):
        pixels &= ~masks["ignore"]
        if pixels.any():
            y, x = np.nonzero(pixels)
            _, _, stats, _ = cv2.connectedComponentsWithStats(
                pixels.astype(np.uint8), connectivity=8
            )
            components = sorted(stats[1:].tolist(), key=lambda item: (-item[4], item[1], item[0]))
            conflicts.append(
                {
                    "layers": list(names),
                    "pixels": int(pixels.sum()),
                    "box": [int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1],
                    "components": len(components),
                    "boxes": [[x, y, x + w, y + h] for x, y, w, h, _ in components[:50]],
                }
            )
    try:
        reference_masks(data)
        geometry_error = None
    except ValueError as error:
        geometry_error = str(error)
    missing = [
        key
        for key in ("author", "reviewer", "date", "version")
        if not isinstance(metadata.get(key), str) or not metadata[key].strip()
    ]
    valid_date = False
    if "date" not in missing:
        try:
            date.fromisoformat(metadata["date"])
            valid_date = True
        except ValueError:
            pass
    declarations = [key for key in ("independent", "reviewed") if metadata.get(key) is not True]
    return {
        "mode": "manual_drawing_preflight_not_quality_acceptance",
        "geometry_error": geometry_error,
        "conflicts": conflicts,
        "missing_fields": missing,
        "valid_date": valid_date,
        "missing_declarations": declarations,
        "without_positive_regions": [
            key for key in ("ground", "background") if not (masks[key] & ~masks["ignore"]).any()
        ],
        "export_ready": geometry_error is None and not missing and valid_date and not declarations,
    }


def reference_masks(data):
    """Rasterize only manually entered geometry; unpainted pixels stay ignored."""
    data = validate_annotation(data)
    masks = _polygon_masks(data)
    tree = masks["tree"] | masks["root"]
    labeled = tree | masks["ground"] | masks["background"]
    ignore = ~labeled | masks["ignore"]
    if not (labeled & ~ignore).any():
        raise ValueError("no independently labeled pixels are available")
    if np.any(masks["ground"] & masks["background"] & ~ignore) or any(
        np.any(masks[name] & tree & ~ignore) for name in ("ground", "background")
    ):
        raise ValueError("ground/background/tree labels overlap; correct the manual polygons")
    visibility = data["metadata"].get("visibility")
    if visibility not in ("visible", "confirmed_absent", "unknown"):
        raise ValueError("select an explicit root visibility state")
    root_ignore = ignore | ~masks["root_review_roi"]
    if visibility != "unknown" and not (~root_ignore).any():
        raise ValueError("determinate root visibility requires a manually inspected base ROI")
    if visibility == "visible" and not (masks["root"] & ~root_ignore).any():
        raise ValueError("visible roots require positive manually labeled root pixels")
    if visibility == "confirmed_absent":
        if masks["root"].any() or data["metadata"].get("inspected_root_region") is not True:
            raise ValueError(
                "absence requires explicit human inspection and no positive root labels"
            )
        if np.any(masks["root_review_roi"] & ~labeled & ~masks["ignore"]):
            raise ValueError("review the unpainted pixels inside the inspected root ROI")
    if np.any(masks["root"] & ~masks["root_review_roi"] & ~ignore) and visibility != "unknown":
        raise ValueError("root positives extend beyond the manually reviewed ROI")
    return {
        "root": masks["root"],
        "tree": tree,
        "ground": masks["ground"],
        "background": masks["background"],
        "ignore_root": root_ignore,
        "ignore_ground": ignore,
        "ignore_background": ignore,
    }


def _case_directory(project_path, image_id):
    return Path(project_path).resolve().parent / (
        "case-" + sha256(image_id.encode()).hexdigest()[:16]
    )


def save_annotation_draft(project_path, image_id, data):
    project = load_annotation_project(project_path)
    annotation_image_bytes(project, image_id)
    cleaned = validate_annotation(data)
    payload = {
        "schema": "task-c-manual-polygon-draft-v1",
        "image_id": image_id,
        "source_sha256": next(
            row["sha256"] for row in project["cases"] if row["image_id"] == image_id
        ),
        "saved_at_utc": datetime.now(UTC).isoformat(),
        "editor_version": EDITOR_VERSION,
        **cleaned,
    }
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)
    directory = _case_directory(project_path, image_id)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (
        "draft-" + payload["saved_at_utc"].replace(":", "-") + "-" + uuid4().hex + ".json"
    )
    with target.open("x", encoding="utf-8") as output:
        output.write(encoded)
    return target


def latest_annotation_draft(project_path, image_id):
    project = load_annotation_project(project_path)
    annotation_image_bytes(project, image_id)
    files = sorted(_case_directory(project_path, image_id).glob("draft-*.json"))
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def inspect_annotation_project(project_path):
    """Audit saved drafts only; preserve history and never certify human review."""
    project = load_annotation_project(project_path)
    cases = []
    for case in project["cases"]:
        draft = latest_annotation_draft(project_path, case["image_id"])
        row = {
            "image_id": case["image_id"],
            "source_sha256": case["sha256"],
            "saved": draft is not None,
        }
        if draft is not None:
            row["drawing"] = inspect_annotation(draft)
            row["draft_content_sha256"] = sha256(
                json.dumps(validate_annotation(draft), sort_keys=True, allow_nan=False).encode()
            ).hexdigest()
        cases.append(row)
    return {
        "status": "DRAWING_CHECK_ONLY",
        "quality_gate": "NOT_ASSESSED",
        "selection": project["selection"],
        "project_sha256": sha256(Path(project_path).read_bytes()).hexdigest(),
        "saved_images": sum(row["saved"] for row in cases),
        "drafts_passing_export_checks": sum(
            row.get("drawing", {}).get("export_ready", False) for row in cases
        ),
        "cases": cases,
    }


def export_annotation_reference(project_path, image_id, data):
    project = load_annotation_project(project_path)
    annotation_image_bytes(project, image_id)
    cleaned = validate_annotation(data)
    metadata = cleaned["metadata"]
    for field in ("author", "reviewer", "date", "version"):
        if not isinstance(metadata.get(field), str) or not metadata[field].strip():
            raise ValueError("author, reviewer, date and annotation version are required")
    date.fromisoformat(metadata["date"])
    if metadata.get("independent") is not True or metadata.get("reviewed") is not True:
        raise ValueError("human independence and completed reference review must be declared")
    masks = reference_masks(cleaned)
    draft = save_annotation_draft(project_path, image_id, cleaned)
    directory = draft.parent / ("reference-" + uuid4().hex)
    directory.mkdir()
    artifacts = {}
    for name, mask in masks.items():
        path = directory / f"{name}.png"
        Image.fromarray(mask.astype(np.uint8) * 255).save(path)
        artifacts[name] = {"path": str(path), "sha256": sha256(path.read_bytes()).hexdigest()}
    annotation = {
        key: metadata[key] for key in ("author", "reviewer", "date", "version", "independent")
    }
    annotation.update(
        tool=EDITOR_VERSION,
        reviewed=True,
        review_mode=(
            "self_review"
            if metadata["author"].strip().casefold() == metadata["reviewer"].strip().casefold()
            else "named_reviewer"
        ),
        coverage="manual polygons; unpainted pixels ignored",
        notes=metadata.get("notes", ""),
    )
    source = Path(project["repo_root"]) / "data/standardized" / image_id
    payload = {
        "status": "reference_draft_not_frozen",
        "approval_ref": None,
        "created_at_utc": datetime.now(UTC).isoformat(),
        "annotation_content_sha256": sha256(
            json.dumps(cleaned, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest(),
        "image_id": image_id,
        "image": {"path": str(source), "sha256": sha256(source.read_bytes()).hexdigest()},
        "annotation": annotation,
        "polygon_draft_sha256": sha256(draft.read_bytes()).hexdigest(),
        "tree_reference": artifacts["tree"],
        "prediction_profile_id": None,
        "prediction_code_checkpoint": None,
    }
    for region in ("root", "ground", "background"):
        payload[region] = {
            "reference": artifacts[region],
            "ignore": artifacts[f"ignore_{region}"],
            "prediction": None,
        }
    payload["root"]["visibility"] = metadata["visibility"]
    payload["root"]["prediction_state"] = None
    path = directory / "reference.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
