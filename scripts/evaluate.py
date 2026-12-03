"""Evaluate explicit query cases; the standalone demo uses synthetic data only."""

import argparse
import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass, replace
from datetime import date
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO, StringIO
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs, urlparse

import numpy as np
from PIL import Image

from tree_cbir.models import SegmentationStatus
from tree_cbir.segmentation.root_annotation import (
    annotation_image_bytes,
    create_annotation_project,
    export_annotation_reference,
    inspect_annotation,
    inspect_annotation_project,
    latest_annotation_draft,
    load_annotation_project,
    save_annotation_draft,
)
from tree_cbir.services.retrieval import (
    FixtureGallery,
    build_query_trace,
    fixture_png,
    load_backend,
    retrieve,
)
from tree_cbir.similarity import (
    ranking_profile_digest,
    ranking_profile_from_data,
)


def pixel_metrics(predicted, reference, ignore=None):
    """Offline mask arithmetic; undefined denominators are null, including empty/empty."""
    if (
        predicted.dtype != bool
        or reference.dtype != bool
        or predicted.ndim != 2
        or predicted.shape != reference.shape
    ):
        raise ValueError("expected aligned two-dimensional bool masks")
    ignore = np.zeros_like(reference) if ignore is None else ignore
    if ignore.dtype != bool or ignore.shape != reference.shape:
        raise ValueError("invalid annotation ignore mask")
    support = ~ignore
    prediction, truth = predicted & support, reference & support
    tp = int(np.count_nonzero(prediction & truth))
    fp = int(np.count_nonzero(prediction & ~truth))
    fn = int(np.count_nonzero(~prediction & truth))

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "predicted_area": tp + fp,
        "reference_area": tp + fn,
        "annotated_pixels": int(support.sum()),
        "iou": ratio(tp, tp + fp + fn),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "dice": ratio(2 * tp, 2 * tp + fp + fn),
    }


def _artifact(spec, directory):
    if not isinstance(spec, dict) or not isinstance(spec.get("path"), str) or not spec["path"]:
        raise ValueError("artifact requires a path and SHA-256")
    expected = spec.get("sha256", "")
    if (
        not isinstance(expected, str)
        or len(expected) != 64
        or any(c not in "0123456789abcdef" for c in expected)
    ):
        raise ValueError("artifact SHA-256 must contain 64 lowercase hex digits")
    source = (directory / spec["path"]).resolve().read_bytes()
    if sha256(source).hexdigest() != expected:
        raise ValueError("artifact checksum mismatch")
    return source


def _mask_artifact(spec, directory):
    with Image.open(BytesIO(_artifact(spec, directory))) as image:
        if image.format != "PNG":
            raise ValueError("annotation masks must use lossless PNG")
        values = np.array(image)
    if (
        values.shape != (1024, 768)
        or values.dtype != np.uint8
        or not np.isin(values, [0, 255]).all()
    ):
        raise ValueError("mask must be canonical grayscale PNG with only 0/255 pixels")
    return values == 255


def _protocol_header(path, schema):
    path = Path(path).resolve()
    source = path.read_bytes()
    protocol = json.loads(source)
    if protocol.get("schema") != schema or protocol.get("status") != "frozen":
        raise ValueError("expected a supported frozen protocol; draft templates are not runnable")
    if not isinstance(protocol.get("protocol_id"), str) or not protocol["protocol_id"].strip():
        raise ValueError("protocol identity is required")
    mode = protocol.get("mode")
    if mode not in ("real", "synthetic_fixture"):
        raise ValueError("protocol mode must be explicit")
    if protocol.get("split") not in ("development", "held_out", "fixture") or (
        (mode == "synthetic_fixture") != (protocol.get("split") == "fixture")
    ):
        raise ValueError("protocol mode/split mismatch")
    allowed = None
    if mode == "real":
        if (
            not isinstance(protocol.get("approval_ref"), str)
            or not protocol["approval_ref"].strip()
        ):
            raise ValueError("real protocol requires the recorded owner approval reference")
        raw = _artifact(protocol.get("dataset_manifest"), path.parent)
        rows = list(csv.DictReader(StringIO(raw.decode("utf-8-sig"))))
        if not rows or "output_sha256" not in rows[0]:
            raise ValueError("expected the approved standardization manifest")
        allowed = {row["output_sha256"] for row in rows}
    return protocol, path.parent, sha256(source).hexdigest(), allowed


def _verified_image(spec, directory, allowed):
    source = _artifact(spec, directory)
    if allowed is not None and spec["sha256"] not in allowed:
        raise ValueError("image does not belong to the approved dataset manifest")
    with Image.open(BytesIO(source)) as image:
        if image.size != (768, 1024) or image.mode != "RGB":
            raise ValueError("evaluation images must be standardized 768x1024 RGB")
    return source


def _annotation_metadata(annotation):
    if not isinstance(annotation, dict) or annotation.get("independent") is not True:
        raise ValueError("independent reference annotation is required")
    for field in ("author", "reviewer", "date", "tool", "version"):
        if not isinstance(annotation.get(field), str) or not annotation[field].strip():
            raise ValueError("annotation provenance is incomplete")
    date.fromisoformat(annotation["date"])


def evaluate_segmentation_manifest(path):
    """Score saved predictions offline; reference artifacts never reach runtime inference."""
    protocol, directory, digest, allowed = _protocol_header(path, "task-c-segmentation-v1")
    if (
        not isinstance(protocol.get("annotation_guide"), str)
        or not protocol["annotation_guide"].strip()
    ):
        raise ValueError("a versioned annotation guide is required")
    cases = protocol.get("cases", [])
    if not cases or len({row["image_id"] for row in cases}) != len(cases):
        raise ValueError("expected nonempty unique segmentation cases")
    if len({row["image"]["sha256"] for row in cases}) != len(cases):
        raise ValueError("duplicate segmentation image hashes")
    rows = []
    for case in cases:
        _verified_image(case["image"], directory, allowed)
        _annotation_metadata(case.get("annotation"))
        if not case.get("prediction_profile_id") or not case.get("prediction_code_checkpoint"):
            raise ValueError("prediction profile and code checkpoint are required")
        tree = _mask_artifact(case["tree_reference"], directory)
        predictions = {}
        references, ignored = {}, {}
        row = {
            "image_id": case["image_id"],
            "source_sha256": case["image"]["sha256"],
            "prediction_profile_id": case["prediction_profile_id"],
            "prediction_code_checkpoint": case["prediction_code_checkpoint"],
            "annotation": case["annotation"],
            "regions": {},
        }
        for name in ("root", "ground", "background"):
            region = case[name]
            truth = _mask_artifact(region["reference"], directory)
            predicted = _mask_artifact(region["prediction"], directory)
            ignore = (
                _mask_artifact(region["ignore"], directory)
                if region.get("ignore")
                else np.zeros_like(truth)
            )
            stats = pixel_metrics(predicted, truth, ignore)
            predictions[name] = predicted
            references[name], ignored[name] = truth, ignore
            entry = {
                "pixels": stats,
                "ignored_pixels": int(ignore.sum()),
                "reference_sha256": region["reference"]["sha256"],
                "prediction_sha256": region["prediction"]["sha256"],
                "ignore_sha256": region["ignore"]["sha256"] if region.get("ignore") else None,
            }
            if name == "root":
                visibility = region.get("visibility")
                if visibility not in ("visible", "confirmed_absent", "unknown"):
                    raise ValueError("invalid reference root visibility")
                if (visibility == "visible" and not stats["reference_area"]) or (
                    visibility == "confirmed_absent" and stats["reference_area"]
                ):
                    raise ValueError("root reference visibility contradicts its annotated mask")
                if visibility != "unknown" and not stats["annotated_pixels"]:
                    raise ValueError("determinate root visibility requires annotated support")
                if np.any(truth & ~tree & ~ignore):
                    raise ValueError("tree reference must include all annotated root positives")
                state = SegmentationStatus(region["prediction_state"])
                if state == SegmentationStatus.CONFIRMED_ABSENT and predicted.any():
                    raise ValueError("confirmed-absent prediction contains positive pixels")
                outcome = (
                    "failed"
                    if state in (SegmentationStatus.FAILED, SegmentationStatus.UNAVAILABLE)
                    else "visible"
                    if state == SegmentationStatus.RELIABLE and predicted.any()
                    else "absent"
                    if state == SegmentationStatus.CONFIRMED_ABSENT
                    else "abstained"
                )
                if visibility == "unknown":
                    entry["pixels"] = None
                entry.update(
                    reference_visibility=visibility, prediction_state=state.value, outcome=outcome
                )
                entry["positive_pixels_on_verified_negative"] = (
                    stats["predicted_area"] if visibility == "confirmed_absent" else None
                )
            else:
                if np.any(truth & tree & ~ignore):
                    raise ValueError("context reference contains annotated tree/root positives")
                entry["tree_contamination_pixels"] = int(
                    np.count_nonzero(predicted & tree & ~ignore)
                )
            row["regions"][name] = entry
        row["ground_background_overlap_pixels"] = int(
            np.count_nonzero(predictions["ground"] & predictions["background"])
        )
        jointly_annotated = ~(ignored["ground"] | ignored["background"])
        if np.any(references["ground"] & references["background"] & jointly_annotated):
            raise ValueError("ground/background reference regions overlap")
        rows.append(row)
    summary = {}
    for name in ("root", "ground", "background"):
        summary[name] = {}
        for metric in ("iou", "precision", "recall", "dice"):
            values = [
                row["regions"][name]["pixels"][metric]
                for row in rows
                if row["regions"][name]["pixels"] is not None
                and row["regions"][name]["pixels"][metric] is not None
                and (name != "root" or row["regions"][name]["reference_visibility"] == "visible")
            ]
            summary[name][metric] = {
                "mean": float(np.mean(values)) if values else None,
                "count": len(values),
            }
    roots = [row["regions"]["root"] for row in rows]
    negatives = [row for row in roots if row["reference_visibility"] == "confirmed_absent"]
    summary["root"]["visibility_counts"] = {
        f"{visibility}/{outcome}": sum(
            row["reference_visibility"] == visibility and row["outcome"] == outcome for row in roots
        )
        for visibility in ("visible", "confirmed_absent", "unknown")
        for outcome in ("visible", "absent", "abstained", "failed")
    }
    summary["root"]["verified_negative_count"] = len(negatives)
    positives = [row for row in roots if row["reference_visibility"] == "visible"]
    summary["root"]["visible_reference_count"] = len(positives)
    summary["root"]["visible_detection_sensitivity"] = (
        sum(row["outcome"] == "visible" for row in positives) / len(positives)
        if positives
        else None
    )
    summary["root"]["false_positive_pixels_on_verified_negatives"] = sum(
        row["positive_pixels_on_verified_negative"] for row in negatives
    )
    summary["root"]["false_positive_image_rate"] = (
        sum(row["positive_pixels_on_verified_negative"] > 0 for row in negatives) / len(negatives)
        if negatives
        else None
    )
    return {
        "mode": protocol["mode"],
        "split": protocol["split"],
        "annotation_guide": protocol["annotation_guide"],
        "protocol_id": protocol["protocol_id"],
        "protocol_sha256": digest,
        "quality_gate": "NOT_ASSESSED",
        "cases": len(rows),
        "summary": summary,
        "results": rows,
    }


def evaluate_five(ids, relevant, *, judged=None, relevant_total=None):
    """Use five slots; partial judgments cannot establish precision or total recall.

    ``judged=None`` with a relevance set declares a complete gallery relevance
    set (as in the fixture). ``relevant=None`` means no relevance judgments.
    For partial judgments, supply judged IDs and an independently known relevant
    total if available. Unjudged returned images are never assumed irrelevant.
    """
    if len(ids) > 5 or len(set(ids)) != len(ids):
        raise ValueError("expected at most five distinct results")
    if relevant is None:
        return {"precision_at_5": None, "recall_at_5": None}
    relevant = set(relevant)
    if judged is not None and not relevant.issubset(judged):
        raise ValueError("relevant IDs must have judgments")
    if relevant_total is None and judged is None:
        relevant_total = len(relevant)
    if relevant_total is not None and (
        not isinstance(relevant_total, int) or relevant_total < len(relevant)
    ):
        raise ValueError("invalid relevant gallery total")
    hits = len(set(ids) & relevant)
    all_judged = judged is None or set(ids).issubset(judged)
    return {
        "precision_at_5": hits / 5 if all_judged else None,
        "recall_at_5": hits / relevant_total if all_judged and relevant_total else None,
    }


@dataclass(frozen=True)
class EvaluationCase:
    query_id: str
    source: bytes
    relevant: frozenset[str] | None = None
    judged: frozenset[str] | None = None
    relevant_total: int | None = None


def load_retrieval_protocol(path):
    """Verify frozen inputs and assessor judgments without invoking an extractor."""
    protocol, directory, digest, allowed = _protocol_header(path, "task-c-retrieval-v1")
    if not protocol.get("relevance_rubric") or not protocol.get("gallery_id"):
        raise ValueError("relevance rubric and gallery ID are required")
    profile = ranking_profile_from_data(protocol.get("ranking", {}))
    gallery, queries = protocol.get("gallery", []), protocol.get("queries", [])
    if not gallery or not queries:
        raise ValueError("protocol requires gallery and query manifests")
    gallery_hashes, query_hashes = {}, set()
    gallery_groups, query_groups = set(), set()
    identifiers = set()
    complete_groups = True
    for row, id_field, group_set in [
        *((row, "image_id", gallery_groups) for row in gallery),
        *((row, "query_id", query_groups) for row in queries),
    ]:
        identifier = row.get(id_field)
        if not isinstance(identifier, str) or not identifier.strip() or identifier in identifiers:
            raise ValueError("duplicate or overlapping query/gallery IDs")
        identifiers.add(identifier)
        _verified_image(row["image"], directory, allowed)
        image_hash = row["image"]["sha256"]
        if image_hash in gallery_hashes.values() or image_hash in query_hashes:
            raise ValueError("duplicate or overlapping query/gallery image hashes")
        if id_field == "image_id":
            gallery_hashes[identifier] = image_hash
        else:
            query_hashes.add(image_hash)
        group = row.get("group_id")
        if group is None:
            complete_groups = False
        elif not isinstance(group, str) or not group.strip():
            raise ValueError("group ID must be a known nonempty identity or null")
        else:
            group_set.add(group)
    if gallery_groups & query_groups:
        raise ValueError("known same-tree/near-duplicate group leakage")
    gallery_ids = set(gallery_hashes)
    cases = []
    for row in queries:
        scope = row.get("judgment_scope")
        judgments = row.get("judgments")
        relevant, judged, total = None, None, None
        if scope == "none":
            if judgments not in (None, {}) or row.get("relevant_total") is not None:
                raise ValueError("unjudged query cannot carry relevance claims")
        elif scope in ("partial", "complete"):
            if (
                not isinstance(judgments, dict)
                or not judgments
                or not set(judgments).issubset(gallery_ids)
                or any(type(v) is not bool for v in judgments.values())
            ):
                raise ValueError("judgments must map gallery IDs to explicit JSON booleans")
            assessors = row.get("assessors")
            if (
                not isinstance(assessors, list)
                or not assessors
                or not all(isinstance(a, str) and a.strip() for a in assessors)
            ):
                raise ValueError("judgments require assessor provenance")
            date.fromisoformat(row.get("assessment_date", ""))
            relevant = frozenset(key for key, value in judgments.items() if value)
            if scope == "complete":
                if set(judgments) != gallery_ids:
                    raise ValueError("complete judgments must cover the whole frozen gallery")
                total = len(relevant)
                if row.get("relevant_total", total) != total:
                    raise ValueError("relevant total contradicts complete judgments")
            else:
                judged = frozenset(judgments)
                total = row.get("relevant_total")
                if total is not None and (
                    not row.get("relevant_total_source")
                    or type(total) is not int
                    or not len(relevant) <= total <= len(gallery_ids)
                ):
                    raise ValueError("partial-judgment recall needs a sourced valid gallery total")
        else:
            raise ValueError("explicit judgment_scope is required")
        cases.append(
            EvaluationCase(
                row["query_id"], _artifact(row["image"], directory), relevant, judged, total
            )
        )
    return {
        "protocol": protocol,
        "protocol_sha256": digest,
        "profile": profile,
        "cases": tuple(cases),
        "gallery_hashes": gallery_hashes,
        "known_group_separation_verified": True,
        "all_group_identities_known": complete_groups,
    }


def evaluate_frozen_protocol(path, backend):
    loaded = load_retrieval_protocol(path)
    protocol, profile = loaded["protocol"], loaded["profile"]
    if protocol["mode"] != "real":
        raise ValueError("production backend requires an explicit real protocol")
    if protocol["gallery_id"] != backend.gallery_id or ranking_profile_digest(
        profile
    ) != ranking_profile_digest(backend.profile):
        raise ValueError("backend gallery or ranking configuration differs from frozen protocol")
    if dict(backend.image_sha256) != loaded["gallery_hashes"]:
        raise ValueError("backend candidate manifest differs from frozen protocol")
    report = evaluate_queries(
        loaded["cases"],
        extract=backend.query,
        gallery=backend.records,
        profile=profile,
        gallery_hashes=loaded["gallery_hashes"].values(),
    )
    report.update(
        mode="real",
        split=protocol["split"],
        protocol_id=protocol["protocol_id"],
        protocol_sha256=loaded["protocol_sha256"],
        gallery_id=backend.gallery_id,
        relevance_rubric=protocol["relevance_rubric"],
        approval_ref=protocol["approval_ref"],
        known_group_separation_verified=loaded["known_group_separation_verified"],
        all_group_identities_known=loaded["all_group_identities_known"],
        quality_gate="NOT_ASSESSED",
    )
    return report


def write_protocol_templates(directory):
    """Create empty drafts; never invent corpus identities, annotations or approvals."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    common = {
        "status": "draft",
        "mode": "real",
        "split": "development",
        "protocol_id": None,
        "approval_ref": None,
        "dataset_manifest": None,
    }
    templates = {
        "retrieval_protocol.json": {
            **common,
            "schema": "task-c-retrieval-v1",
            "gallery_id": None,
            "relevance_rubric": "task-c-relevance-proposal-v1 (pending owner review)",
            "ranking": None,
            "gallery": [],
            "queries": [],
        },
        "segmentation_protocol.json": {
            **common,
            "schema": "task-c-segmentation-v1",
            "annotation_guide": "task-c-label-guide-proposal-v1",
            "cases": [],
        },
        "ranking_proposal.json": {
            "status": "draft",
            "approval_ref": None,
            "metric": "bounded-mae-with-unit-missing-cost-v1",
            "group_order": ["trunk", "canopy", "branch", "root", "context"],
            "proposed_weights": [0.35, 0.30, 0.15, 0.10, 0.10],
            "proposed_min_query_coverage": 0.5,
            "proposed_min_pair_coverage": 0.45,
            "morphology_gate": "positive shared trunk or canopy evidence",
            "profile_id": None,
            "extractor_id": None,
            "fit_id": None,
            "active": None,
            "note": "Uncalibrated development proposal; do not enable as production defaults.",
        },
    }
    if any((directory / name).exists() for name in templates):
        raise FileExistsError("template destination already contains a draft/frozen file")
    for name, payload in templates.items():
        with (directory / name).open("x", encoding="utf-8") as output:
            json.dump(payload, output, indent=2, allow_nan=False)
            output.write("\n")
    return {"status": "DRAFT", "created": [str(directory / name) for name in templates]}


def evaluate_queries(cases, *, extract, gallery, profile, gallery_hashes=None):
    """Keep failures and abstentions in the denominator; do not fit/tune anything.

    The caller supplies frozen splits, relevance protocol and accepted M2/M3
    dependencies. This runner verifies ID separation and, when supplied, exact
    image hash separation. Near-duplicate/same-tree separation remains a dataset
    review obligation. Runtime excludes gallery construction and includes image
    preprocessing, extraction, supplied normalization and exhaustive ranking.
    """
    cases, gallery = tuple(cases), tuple(gallery)
    if not cases or len({case.query_id for case in cases}) != len(cases):
        raise ValueError("expected nonempty cases with unique query IDs")
    gallery_ids = {record.image_id for record in gallery}
    hashes = [sha256(case.source).hexdigest() for case in cases]
    if any(not case.query_id.strip() or case.query_id in gallery_ids for case in cases):
        raise ValueError("query/gallery ID leakage")
    if len(set(hashes)) != len(hashes):
        raise ValueError("duplicate query image hashes")
    if gallery_hashes is not None and set(hashes) & set(gallery_hashes):
        raise ValueError("query/gallery image hash leakage")
    for case in cases:
        if case.relevant is not None and not set(case.relevant).issubset(gallery_ids):
            raise ValueError("relevance refers to an image outside the gallery")
        if case.judged is not None and not set(case.judged).issubset(gallery_ids):
            raise ValueError("judgments refer to an image outside the gallery")
        evaluate_five([], case.relevant, judged=case.judged, relevant_total=case.relevant_total)
    rows = []
    for case, image_hash in zip(cases, hashes, strict=True):
        started = perf_counter()
        row = {"query_id": case.query_id, "source_sha256": image_hash}
        try:
            _, evidence, result = retrieve(
                case.source, extract=extract, gallery=gallery, profile=profile
            )
            ids = [match.image_id for match in result.matches]
            row.update(
                status=result.status,
                ids=ids,
                eligible=result.eligible_count,
                valid_features=int(evidence.raw_valid.sum()),
                scoring_features=int((evidence.record.valid & profile.active).sum()),
                trace=build_query_trace(evidence, result, profile),
            )
        except Exception as error:
            ids = []
            row.update(status="failed", ids=[], eligible=0, error_type=type(error).__name__)
        row["query_seconds"] = perf_counter() - started
        row.update(
            evaluate_five(
                ids, case.relevant, judged=case.judged, relevant_total=case.relevant_total
            )
        )
        rows.append(row)

    def mean_metric(name, successful_only=False):
        values = [
            row[name]
            for row in rows
            if row[name] is not None and (not successful_only or row["status"] == "ok")
        ]
        return {"mean": float(np.mean(values)) if values else None, "count": len(values)}

    completed = sum(row["status"] == "ok" for row in rows)
    return {
        "profile": profile.profile_id,
        "extractor": profile.extractor_id,
        "fit": profile.fit_id,
        "weights": list(profile.weights),
        "min_query_coverage": profile.min_query_coverage,
        "min_pair_coverage": profile.min_pair_coverage,
        "queries": len(rows),
        "completed": completed,
        "completion_rate": completed / len(rows),
        "failures": sum(row["status"] == "failed" for row in rows),
        "id_separation_verified": True,
        "hash_separation_verified": gallery_hashes is not None,
        "latency_seconds": {
            "median": float(np.median([row["query_seconds"] for row in rows])),
            "p95": float(np.percentile([row["query_seconds"] for row in rows], 95)),
            "count": len(rows),
        },
        "precision_at_5": mean_metric("precision_at_5"),
        "recall_at_5": mean_metric("recall_at_5"),
        "successful_precision_at_5": mean_metric("precision_at_5", True),
        "successful_recall_at_5": mean_metric("recall_at_5", True),
        "results": rows,
    }


ANNOTATION_HTML = r"""<!doctype html>
<html lang="vi"><meta charset="utf-8"><title>Khoanh vùng trên ảnh cây</title>
<style>
body{font:15px system-ui;margin:18px;background:#f4f6f5;color:#172b24}
h1{font-size:22px;margin:0 0 8px}
main{display:grid;grid-template-columns:minmax(380px,1fr) 330px;gap:20px}
canvas{display:block;width:min(100%,768px);height:auto;background:white;
cursor:crosshair;border:1px solid #abb9b1}
aside{background:white;padding:16px;border-radius:8px;align-self:start}
label{display:block;margin:10px 0 5px}
input:not([type=checkbox]),select,textarea{box-sizing:border-box;width:100%;padding:7px}
button{margin:5px 2px;padding:9px;border:1px solid #587565;background:white;
border-radius:5px;cursor:pointer}
.primary{background:#185c43;color:white}#status{white-space:pre-wrap;padding:12px;background:#e7eee9}
.note{font-size:13px;color:#52675c}fieldset{border:1px solid #bdc8c0;margin-top:12px}
#layer-help{padding:9px;background:#eef5f0;border-left:3px solid #368264}
ol{padding-left:20px;line-height:1.5}summary{cursor:pointer;margin:12px 0 6px}
@media(max-width:800px){main{display:block}aside{margin-top:15px}}
</style><h1>Khoanh vùng trên ảnh cây</h1>
<p>Bạn chỉ cho chương trình biết đâu là rễ, cây, đất và cảnh phía sau.</p>
<main><section><canvas id="canvas" width="768" height="1024"></canvas></section><aside>
<label>Chọn ảnh</label><select id="image"></select>
<label>Bạn muốn khoanh phần nào?</label><select id="layer">
<option value="root">Rễ nhìn thấy trên mặt đất (đỏ)</option>
<option value="tree">Thân, cành và lá của cây (xanh lá)</option>
<option value="ground">Đất, cỏ hoặc vỉa hè (nâu)</option>
<option value="background">Cảnh phía sau cây (xanh dương)</option>
<option value="ignore">Chỗ mờ hoặc bị che (xám)</option>
<option value="root_review_roi">Khu vực quanh gốc đã xem kỹ (viền vàng)</option></select>
<p id="layer-help" class="note"></p>
<ol class="note"><li>Chọn phần muốn khoanh ở ô trên.</li>
<li>Bấm quanh mép vùng đó, ít nhất 3 điểm.</li>
<li>Nhấn <b>Vẽ xong vùng này</b>. Bạn có thể khoanh thêm vùng khác.</li></ol>
<button id="close">Vẽ xong vùng này</button><button id="undo">Xóa điểm vừa bấm</button>
<button id="remove">Xóa vùng cuối ở mục này</button><div id="counts" class="note"></div>
<fieldset><legend>Thông tin người làm</legend>
<label>Bạn có nhìn rõ rễ không?</label><select id="visibility">
<option value="unknown">Không rõ / bị che</option>
<option value="visible">Có, nhìn thấy rễ</option>
<option value="confirmed_absent">Nhìn rõ gốc nhưng không có rễ nổi</option></select>
<label>Tên người khoanh vùng</label><input id="author" maxlength="100">
<label>Ai đã xem lại các vùng bạn vẽ?</label><input id="reviewer" maxlength="100">
<p class="note">Bạn có thể tự kiểm tra rồi nhập tên mình ở đây. Không bắt buộc người khác.</p>
<label>Ngày thực hiện</label><input id="date" type="date">
<input id="version" type="hidden" value="manual-v1">
<details><summary>Ghi chú thêm (không bắt buộc)</summary>
<label>Điều bạn chưa chắc chắn</label><textarea id="notes" rows="3"
placeholder="Ví dụ: cỏ che một phần gốc, khó phân biệt rễ với cành rơi."></textarea></details>
<label><input id="inspected_root_region" type="checkbox">
Tôi đã nhìn kỹ khu vực quanh gốc vừa khoanh.</label>
<label><input id="independent" type="checkbox">
Tôi tự đánh dấu từ ảnh gốc, không chép kết quả máy khoanh.</label>
<label><input id="reviewed" type="checkbox">
Bản vẽ đã được xem lại (có thể do chính tôi).</label></fieldset>
<button id="save" class="primary">Lưu để làm tiếp</button>
<button id="check">Kiểm tra bản vẽ</button>
<button id="export">Lưu bản đã kiểm tra</button>
<div id="check-result" class="note" aria-live="polite"></div>
<p class="note">Bạn có thể lưu để làm tiếp bất cứ lúc nào.
Các vùng đã vẽ sẽ dùng làm đáp án để kiểm tra chương trình.</p>
<details><summary>Nơi lưu trên máy</summary><code id="saved-path"></code></details>
<div id="status">Đang tải ảnh…</div></aside></main>
<script>
const $=id=>document.getElementById(id),canvas=$('canvas'),ctx=canvas.getContext('2d');
const layers=['root','tree','ground','background','ignore','root_review_roi'];
const colors={root:'#ff3b30',tree:'#00a85a',ground:'#a66a2b',background:'#2786ed',
ignore:'#a0a0a0',root_review_roi:'#ffc400'};
const labels={root:'Rễ',tree:'Cây',ground:'Đất',background:'Nền',ignore:'Bỏ qua',
root_review_roi:'Vùng gốc'};
const help={
root:'Khoanh phần rễ bạn nhìn thấy trên mặt đất, gần gốc cây. Nếu không nhìn rõ, đừng cố vẽ.',
tree:'Khoanh thân, cành và lá của cây chính trong ảnh. Phần rễ dùng mục Rễ ở trên.',
ground:'Khoanh đất, cỏ, vỉa hè quanh chân cây. Tránh phần thân và rễ.',
background:'Khoanh trời, tường hoặc cảnh ở phía sau cây. Tránh cây và mặt đất.',
ignore:'Khoanh chỗ bị che, mờ hoặc khó nhận ra. Chỗ này sẽ được bỏ qua khi so sánh đúng/sai.',
root_review_roi:'Khoanh một vùng quanh chân cây mà bạn đã nhìn kỹ. '
  +'Sau đó vẫn khoanh riêng rễ, đất hoặc cây bên trong vùng này.'
};
const fields=['visibility','author','reviewer','date','version','notes',
'inspected_root_region','independent','reviewed'];
let shapes={},points=[],currentId=null,image=new Image(),drawingCheck=null;
let activeLayer=$('layer').value;
function status(message,bad=false){
  $('status').textContent=message;
  $('status').style.color=bad?'#a01818':'#172b24';
}
async function request(url,body){
  const options=body===undefined?{}:{method:'POST',
    headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};
  const response=await fetch(url,options),value=await response.json();
  if(!response.ok)throw Error(value.error||'Không thực hiện được thao tác');
  return value;
}
function paint(){
  ctx.clearRect(0,0,768,1024);
  if(image.complete&&image.naturalWidth)ctx.drawImage(image,0,0,768,1024);
  for(const key of layers){
    for(const polygon of shapes[key]||[]){
      ctx.beginPath();
      polygon.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));ctx.closePath();
      ctx.strokeStyle=colors[key];ctx.lineWidth=2;
      if(key!=='root_review_roi'){
        ctx.globalAlpha=.28;ctx.fillStyle=colors[key];ctx.fill();
      }
      ctx.globalAlpha=1;ctx.stroke();
    }
  }
  if(points.length){
    ctx.beginPath();points.forEach((p,i)=>i?ctx.lineTo(...p):ctx.moveTo(...p));
    ctx.strokeStyle=colors[activeLayer];ctx.lineWidth=2;ctx.stroke();
    for(const p of points){
      ctx.beginPath();ctx.arc(...p,3,0,Math.PI*2);ctx.fillStyle=ctx.strokeStyle;ctx.fill();
    }
  }
  if(drawingCheck){
    ctx.save();ctx.strokeStyle='#b000b5';ctx.fillStyle='#b000b5';ctx.lineWidth=3;
    ctx.setLineDash([7,4]);ctx.font='bold 18px system-ui';
    drawingCheck.conflicts.forEach((item,i)=>{
      for(const [x0,y0,x1,y1]of item.boxes){
        const x=Math.max(0,x0-4),y=Math.max(0,y0-4);
        ctx.strokeRect(x,y,Math.max(10,x1-x0+8),Math.max(10,y1-y0+8));
        ctx.fillText(String(i+1),x+4,y+20);
      }
    });ctx.restore();
  }
  $('counts').textContent=layers.map(k=>labels[k]+': '+(shapes[k]||[]).length+' vùng').join(' · ');
  $('layer-help').textContent=help[activeLayer];
}
function metadata(){
  return Object.fromEntries(fields.map(k=>
    [k,$(k).type==='checkbox'?$(k).checked:$(k).value]));
}
function clearCheck(){drawingCheck=null;$('check-result').replaceChildren();}
async function checkDrawing(){
  if(points.length)throw Error('Hãy nhấn Vẽ xong vùng này trước khi kiểm tra.');
  const body={image_id:currentId,annotation:{metadata:metadata(),polygons:shapes}};
  const snapshot=JSON.stringify(body);
  const checked=await request('/api/check',body);
  if(snapshot!==JSON.stringify({image_id:currentId,annotation:{metadata:metadata(),polygons:shapes}})){
    throw Error('Bản vẽ đã thay đổi. Hãy bấm Kiểm tra bản vẽ lần nữa.');
  }
  drawingCheck=checked;
  const messages=[];
  if(checked.geometry_error)messages.push(checked.geometry_error);
  checked.conflicts.forEach((item,i)=>messages.push(
    'Khung tím '+(i+1)+': '+item.layers.map(k=>labels[k]).join(' và ')+' đang chồng nhau.'));
  if(checked.conflicts.some(item=>item.components>item.boxes.length))messages.push(
    'Có nhiều chỗ chồng nhau. Khung tím hiển thị tối đa 50 chỗ lớn nhất cho mỗi cặp vùng.');
  const names={author:'tên bạn',reviewer:'tên người xem lại',date:'ngày thực hiện',
    version:'phiên bản lưu'};
  if(checked.missing_fields.length)messages.push(
    'Còn thiếu: '+checked.missing_fields.map(k=>names[k]).join(', ')+'.');
  if(!checked.valid_date&&!checked.missing_fields.includes('date'))
    messages.push('Ngày thực hiện chưa đúng.');
  if(checked.missing_declarations.includes('independent'))
    messages.push('Chưa xác nhận bạn tự khoanh từ ảnh gốc.');
  if(checked.missing_declarations.includes('reviewed'))
    messages.push('Chưa xác nhận đã có người xem lại.');
  checked.without_positive_regions.forEach(k=>messages.push(
    'Chưa có vùng '+labels[k].toLowerCase()+' làm mẫu.'));
  if(checked.conflicts.length)messages.push(
    'Chỉ dùng vùng xám cho chỗ thật sự khó phân biệt; phần rõ ràng cần khoanh lại.');
  $('check-result').replaceChildren();
  for(const message of messages){
    const p=document.createElement('p');p.textContent=message;$('check-result').append(p);
  }
  status(checked.export_ready?
    'Đủ thông tin để lưu bản đã kiểm tra. Đây chưa phải kết quả chấm chương trình.':
    'Còn việc cần hoàn tất trước khi lưu bản đã kiểm tra. Bạn vẫn có thể Lưu để làm tiếp.');
  paint();return checked;
}
async function persist(exported=false){
  if(points.length)throw Error('Nhấn Vẽ xong vùng này hoặc xóa các điểm đang vẽ trước khi lưu.');
  const value=await request(exported?'/api/export':'/api/save',{
    image_id:currentId,annotation:{metadata:metadata(),polygons:shapes}});
  $('saved-path').textContent=value.path;
  status(exported?'Đã lưu bản người kiểm tra đã xem lại.':'Đã lưu. Bạn có thể quay lại làm tiếp.');
  return value;
}
async function load(id){
  clearCheck();currentId=id;shapes=Object.fromEntries(layers.map(k=>[k,[]]));points=[];
  fields.forEach(k=>{
    if($(k).type==='checkbox')$(k).checked=false;
    else $(k).value=k==='visibility'?'unknown':k==='version'?'manual-v1':k==='date'?
      new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Ho_Chi_Minh'}):'';
  });
  const saved=await request('/api/draft?id='+encodeURIComponent(id));
  if(saved.draft){
    shapes=saved.draft.polygons;
    for(const [k,v]of Object.entries(saved.draft.metadata)){
      if(fields.includes(k)){
        if($(k).type==='checkbox')$(k).checked=v===true;else $(k).value=v??'';
      }
    }
  }
  image=new Image();image.onload=paint;
  image.onerror=()=>status('Không tải được ảnh gốc đúng phiên bản.',true);
  image.src='/api/image?id='+encodeURIComponent(id);
  $('saved-path').textContent='';
  status('Chọn phần muốn khoanh, rồi bấm các điểm quanh vùng đó.');paint();
}
canvas.onclick=e=>{
  if(!currentId)return;
  clearCheck();
  const box=canvas.getBoundingClientRect();
  points.push([
    Math.max(0,Math.min(767,Math.round((e.clientX-box.left)*768/box.width))),
    Math.max(0,Math.min(1023,Math.round((e.clientY-box.top)*1024/box.height)))
  ]);paint();
};
$('close').onclick=()=>{
  if(points.length<3){status('Cần ít nhất 3 điểm.',true);return;}
  clearCheck();(shapes[activeLayer]??=[]).push(points);points=[];paint();
};
$('undo').onclick=()=>{clearCheck();points.pop();paint();};
$('remove').onclick=()=>{clearCheck();(shapes[activeLayer]||[]).pop();paint();};
$('layer').onchange=()=>{
  if(points.length){
    $('layer').value=activeLayer;
    status('Vẽ xong vùng này hoặc xóa các điểm trước khi chọn mục khác.',true);return;
  }
  activeLayer=$('layer').value;paint();
};
$('save').onclick=()=>persist().catch(e=>status(e.message,true));
$('check').onclick=()=>checkDrawing().catch(e=>status(e.message,true));
for(const k of fields)$(k).addEventListener('input',()=>{clearCheck();paint();});
$('export').onclick=()=>persist(true).catch(e=>status(e.message,true));
$('image').onchange=async()=>{
  const next=$('image').value;
  try{if(currentId)await persist();await load(next);}
  catch(e){$('image').value=currentId;status(e.message,true);}
};
request('/api/project').then(async project=>{
  for(const item of project.cases){
    const option=document.createElement('option');
    option.value=item.image_id;option.textContent=item.image_id;$('image').append(option);
  }
  await load(project.cases[0].image_id);
}).catch(e=>status(e.message,true));
</script></html>"""


def annotation_server(project_path, port=8766):
    """Serve only selected original images and manual annotation operations on loopback."""
    project_path = Path(project_path).resolve()
    load_annotation_project(project_path)

    class Handler(BaseHTTPRequestHandler):
        def _message(self, error):
            messages = {
                "no independently labeled pixels are available": (
                    "Chưa có vùng nào được đánh dấu."
                ),
                "ground/background/tree labels overlap; correct the manual polygons": (
                    "Các vùng đất, cảnh phía sau và cây đang chồng nhau. "
                    "Hãy khoanh lại hoặc chọn 'Chỗ mờ hoặc bị che' cho phần chưa chắc."
                ),
                "determinate root visibility requires a manually inspected base ROI": (
                    "Hãy chọn 'Khu vực quanh gốc đã xem kỹ' và khoanh vùng đó "
                    "trước khi chọn có hay không có rễ nổi."
                ),
                "visible roots require positive manually labeled root pixels": (
                    "Bạn chọn nhìn thấy rễ nhưng chưa khoanh rễ trong khu vực quanh gốc đã xem kỹ."
                ),
                "author, reviewer, date and annotation version are required": (
                    "Hãy điền tên người khoanh vùng, người xem lại và ngày thực hiện."
                ),
                "human independence and completed reference review must be declared": (
                    "Hãy xác nhận bạn tự khoanh từ ảnh gốc và đã có người xem lại. "
                    "Nếu chưa xong, chọn 'Lưu để làm tiếp'."
                ),
                "absence requires explicit human inspection and no positive root labels": (
                    "Chỉ chọn không có rễ nổi khi đã nhìn rõ khu vực quanh gốc "
                    "và không có phần nào được khoanh là rễ."
                ),
                "review the unpainted pixels inside the inspected root ROI": (
                    "Trong khu vực quanh gốc vẫn còn chỗ chưa khoanh. "
                    "Hãy khoanh phần đó là rễ, cây, đất, cảnh phía sau hoặc chỗ chưa rõ."
                ),
                "root positives extend beyond the manually reviewed ROI": (
                    "Phần rễ đã khoanh nằm ngoài khu vực quanh gốc đã xem kỹ. "
                    "Hãy khoanh khu vực quanh gốc rộng hơn để chứa đủ phần rễ đó."
                ),
            }
            return messages.get(
                str(error), str(error) if isinstance(error, ValueError) else type(error).__name__
            )

        def _error(self, error):
            self._send(400, {"error": self._message(error)})

        def _send(self, status, value, content_type="application/json; charset=utf-8"):
            data = (
                value
                if isinstance(value, bytes)
                else json.dumps(value, ensure_ascii=False).encode("utf-8")
            )
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            try:
                route = urlparse(self.path)
                if route.path == "/":
                    self._send(200, ANNOTATION_HTML.encode("utf-8"), "text/html; charset=utf-8")
                    return
                project = load_annotation_project(project_path)
                if route.path == "/api/project":
                    self._send(200, {"cases": project["cases"], "status": "draft"})
                elif route.path in ("/api/image", "/api/draft"):
                    image_id = parse_qs(route.query).get("id", [""])[0]
                    if route.path == "/api/image":
                        self._send(200, annotation_image_bytes(project, image_id), "image/jpeg")
                    else:
                        self._send(200, {"draft": latest_annotation_draft(project_path, image_id)})
                else:
                    self._send(404, {"error": "Không có đường dẫn này."})
            except (ValueError, OSError, KeyError, TypeError) as error:
                self._error(error)

        def do_POST(self):
            allowed = {
                f"http://127.0.0.1:{self.server.server_port}",
                f"http://localhost:{self.server.server_port}",
            }
            if self.headers.get("Origin") not in (None, *allowed):
                self._send(403, {"error": "Chỉ nhận thao tác từ trang gán nhãn cục bộ."})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if (
                    not 0 < length <= 2_000_000
                    or self.headers.get_content_type() != "application/json"
                ):
                    raise ValueError("invalid annotation request size or content type")
                payload = json.loads(self.rfile.read(length))
                if self.path == "/api/check":
                    annotation_image_bytes(
                        load_annotation_project(project_path), payload["image_id"]
                    )
                    report = inspect_annotation(payload["annotation"])
                    if report["geometry_error"]:
                        report["geometry_error"] = self._message(
                            ValueError(report["geometry_error"])
                        )
                    self._send(200, report)
                    return
                if self.path == "/api/save":
                    path = save_annotation_draft(
                        project_path, payload["image_id"], payload["annotation"]
                    )
                elif self.path == "/api/export":
                    path = export_annotation_reference(
                        project_path, payload["image_id"], payload["annotation"]
                    )
                else:
                    self._send(404, {"error": "Không có thao tác này."})
                    return
                self._send(200, {"path": str(path), "status": "draft_not_frozen"})
            except (ValueError, OSError, KeyError, TypeError) as error:
                self._error(error)

        def log_message(self, format, *args):
            return

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def prepare_mask_protocol(project_path, prediction_run, destination, code_checkpoint):
    """Bind reviewed human references to already frozen outputs; no inference or approval."""
    project_path, prediction_run = Path(project_path).resolve(), Path(prediction_run).resolve()
    project = load_annotation_project(project_path)
    if (
        not isinstance(code_checkpoint, str)
        or len(code_checkpoint) != 40
        or any(c not in "0123456789abcdef" for c in code_checkpoint)
    ):
        raise ValueError("supply the recorded 40-digit prediction code checkpoint")
    freeze_path = prediction_run / "freeze.json"
    freeze = json.loads(freeze_path.read_text(encoding="utf-8"))
    if not freeze.get("profile_identity") or not freeze.get("images"):
        raise ValueError("prediction run requires a frozen identity/image manifest")
    cases = []
    missing = []
    for case in project["cases"]:
        image_id = case["image_id"]
        folder = project_path.parent / ("case-" + sha256(image_id.encode()).hexdigest()[:16])
        references = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in folder.glob("reference-*/reference.json")
        ]
        if not references:
            missing.append(image_id)
            continue
        reference = max(references, key=lambda item: item["created_at_utc"])
        draft = latest_annotation_draft(project_path, image_id)
        cleaned = {key: draft[key] for key in ("metadata", "polygons")}
        content_hash = sha256(
            json.dumps(cleaned, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()
        if content_hash != reference["annotation_content_sha256"]:
            raise ValueError("manual draft changed since reference review; review/export it again")
        if (
            freeze["images"].get(image_id) != case["sha256"]
            or reference["image"]["sha256"] != case["sha256"]
        ):
            raise ValueError("prediction/reference source image versions differ")
        trace_path = prediction_run / f"{Path(image_id).stem}-trace.json"
        trace = json.loads(trace_path.read_text(encoding="utf-8"))
        if trace.get("source_sha256") != case["sha256"]:
            raise ValueError("prediction trace source hash mismatch")
        _annotation_metadata(reference["annotation"])
        _mask_artifact(reference["tree_reference"], project_path.parent)
        for name in ("root", "ground", "background"):
            _mask_artifact(reference[name]["reference"], project_path.parent)
            _mask_artifact(reference[name]["ignore"], project_path.parent)
            mask = trace.get("masks", {}).get(name)
            reference[name]["prediction"] = (
                {
                    "path": str(prediction_run / mask["path"]),
                    "sha256": sha256((prediction_run / mask["path"]).read_bytes()).hexdigest(),
                }
                if mask
                else None
            )
            reference[name]["prediction_mask_missing"] = mask is None
            if mask:
                _mask_artifact(reference[name]["prediction"], prediction_run)
        reference["root"]["prediction_state"] = SegmentationStatus(
            trace.get("components", {})
            .get("root", {})
            .get("status", SegmentationStatus.FAILED.value)
        ).value
        reference.update(
            prediction_profile_id=freeze["profile_identity"],
            prediction_code_checkpoint=code_checkpoint,
        )
        cases.append(reference)
    if missing:
        raise ValueError("reviewed human references are still missing for: " + ", ".join(missing))
    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    empty = destination / "missing-prediction-empty.png"
    Image.fromarray(np.zeros((1024, 768), dtype=np.uint8)).save(empty)
    for case in cases:
        for name in ("root", "ground", "background"):
            if case[name]["prediction"] is None:
                case[name]["prediction"] = {
                    "path": str(empty),
                    "sha256": sha256(empty.read_bytes()).hexdigest(),
                }
    manifest = (
        Path(project["repo_root"])
        / "outputs/preprocessing/standardization/standardization_manifest.csv"
    )
    payload = {
        "schema": "task-c-segmentation-v1",
        "status": "draft",
        "mode": "real",
        "split": "development",
        "protocol_id": None,
        "approval_ref": None,
        "annotation_guide": project["annotation_guide"],
        "cases": cases,
        "dataset_manifest": {"path": str(manifest), "sha256": project["dataset_manifest_sha256"]},
        "prediction_freeze_sha256": sha256(freeze_path.read_bytes()).hexdigest(),
        "note": (
            "Missing predictions score as empty masks with original failure/uncertainty state; "
            "no absence inference."
        ),
    }
    path = destination / "protocol.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"status": "DRAFT_NOT_FROZEN", "protocol": str(path), "cases": len(cases)}


def run_development_components(
    project_path,
    destination,
    producer_ref,
    *,
    estimated_root_fallback=False,
    estimated_ground=False,
    robust_root_search=False,
):
    """Rehearse actual A/B/C code without promoting it to an accepted M2 registry.

    The annotation project's image list selects this offline run. No human
    polygons, metadata or reference masks are read by any inference callback.
    Existing C parameters and B defaults are frozen unchanged, not tuned here.
    """
    if robust_root_search and not estimated_root_fallback:
        raise ValueError("robust root search requires estimated root fallback")
    try:
        from tree_cbir.segmentation.branch import BranchSegmentationConfig, observe_branch
        from tree_cbir.segmentation.canopy import CanopySegmentationConfig, observe_canopy
    except ImportError:
        raise ValueError(
            "development rehearsal requires the published TASK-B component APIs"
        ) from None
    from tree_cbir.config import FeatureGroup
    from tree_cbir.extractor import ComponentRegistration, extract_features
    from tree_cbir.features.context import ContextConfig
    from tree_cbir.features.root import RootMeasurementConfig
    from tree_cbir.models import AlgorithmVersion, ExtractionProfile, ExtractionProfileKind
    from tree_cbir.preprocessing import preprocess_image
    from tree_cbir.segmentation.context_component import (
        ContextRegionInput,
        make_context_registration,
    )
    from tree_cbir.segmentation.context_region import EstimatedGroundConfig, estimated_ground_region
    from tree_cbir.segmentation.root_candidate import RootCandidateConfig
    from tree_cbir.segmentation.root_component import make_root_registration
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig
    from tree_cbir.segmentation.root_search import RobustRootSearchConfig
    from tree_cbir.segmentation.trunk_component import HYBRID_TRUNK_VERSION, extract_hybrid_trunk

    if (
        not isinstance(producer_ref, str)
        or len(producer_ref) != 40
        or any(char not in "0123456789abcdef" for char in producer_ref)
    ):
        raise ValueError("record the exact 40-digit published B producer commit")
    project_path, destination = Path(project_path).resolve(), Path(destination).resolve()
    project = load_annotation_project(project_path)
    sources = {
        case["image_id"]: annotation_image_bytes(project, case["image_id"])
        for case in project["cases"]
    }
    if len({Path(name).stem for name in sources}) != len(sources):
        raise ValueError("diagnostic output image stems must be unique")
    repo = Path(__file__).resolve().parents[1]
    code = {
        str(path.relative_to(repo)).replace("\\", "/"): sha256(path.read_bytes()).hexdigest()
        for path in (repo / "src/tree_cbir").rglob("*.py")
    }
    code["scripts/evaluate.py"] = sha256(Path(__file__).read_bytes()).hexdigest()
    canopy_config, branch_config = CanopySegmentationConfig(), BranchSegmentationConfig()
    root_fallback = EstimatedRootConfig() if estimated_root_fallback else None
    root_search = RobustRootSearchConfig() if robust_root_search else None
    ground_config = EstimatedGroundConfig() if estimated_ground else None
    kind = ExtractionProfileKind.FIXTURE

    def b_registration(group, observer, config):
        payload = {
            "producer_ref": producer_ref,
            "config": asdict(config),
            "source_sha256": code[f"src/tree_cbir/segmentation/{group.value}.py"],
            "measurement_sha256": code[f"src/tree_cbir/features/{group.value}.py"],
        }
        pin = AlgorithmVersion(
            f"published-b-{group.value}-consumer-rehearsal",
            "1",
            sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
        )
        return ComponentRegistration(
            group, pin, kind, lambda rgb, inputs: observer(rgb, inputs, version=pin, config=config)
        )

    def regions(rgb, inputs):
        if ground_config is not None:
            return estimated_ground_region(rgb, inputs, ground_config, EstimatedRootConfig())
        lower = np.zeros(rgb.shape[:2], dtype=bool)
        lower[768:] = True
        return ContextRegionInput(lower, "unvalidated-bottom-quarter-runtime-only", False)

    registrations = (
        ComponentRegistration(
            FeatureGroup.TRUNK,
            HYBRID_TRUNK_VERSION,
            kind,
            lambda rgb, inputs: extract_hybrid_trunk(rgb),
        ),
        b_registration(FeatureGroup.CANOPY, observe_canopy, canopy_config),
        b_registration(FeatureGroup.BRANCH, observe_branch, branch_config),
        make_root_registration(
            RootCandidateConfig(4, 1, 4, 5),
            RootMeasurementConfig(0.25, 1),
            canny_low=50,
            canny_high=150,
            estimated_fallback=root_fallback,
            robust_search=root_search,
        ),
        make_context_registration(
            ContextConfig("diagnostic-no-approved-colors-v1", {}, 1, 50, 150, 20),
            regions,
            roi_profile=(
                "estimated-visible-trunk-ground-v1:"
                + json.dumps(
                    {
                        "ground": asdict(ground_config),
                        "base_estimator": asdict(EstimatedRootConfig()),
                    },
                    sort_keys=True,
                )
                if ground_config is not None
                else "unvalidated-bottom-quarter-runtime-only-v1"
            ),
        ),
    )
    profile = ExtractionProfile(
        "task-c-actual-abc-development-rehearsal",
        "1",
        kind,
        {item.group: item.version for item in registrations},
    )
    destination.mkdir(parents=True, exist_ok=False)
    freeze = {
        "purpose": "actual_abc_component_wiring_diagnostic_only",
        "selection": project["selection"],
        "producer_ref": producer_ref,
        "project_sha256": sha256(project_path.read_bytes()).hexdigest(),
        "images": {case["image_id"]: case["sha256"] for case in project["cases"]},
        "profile_kind": kind.value,
        "profile_identity": profile.identity,
        "components": {item.group.value: asdict(item.version) for item in registrations},
        "b_configs": {"canopy": asdict(canopy_config), "branch": asdict(branch_config)},
        "root_parameters": asdict(RootCandidateConfig(4, 1, 4, 5)),
        "root_measurement": asdict(RootMeasurementConfig(0.25, 1)),
        "estimated_root_fallback": asdict(root_fallback) if root_fallback else None,
        "robust_root_search": asdict(root_search) if root_search else None,
        "estimated_ground": asdict(ground_config) if ground_config else None,
        "ground_base_estimator": asdict(EstimatedRootConfig()) if ground_config else None,
        "context_roi": "estimated visible-trunk boundary"
        if ground_config
        else "unreliable bottom quarter",
        "source_sha256": code,
        "reference_masks": None,
        "tuning_rounds": 0,
        "algorithm_improvement_round": 3
        if robust_root_search
        else 1
        if estimated_root_fallback or estimated_ground
        else 0,
        "quality_gate": "NOT_ASSESSED",
        "production_approval": False,
    }
    (destination / "freeze.json").write_text(json.dumps(freeze, indent=2), encoding="utf-8")
    rows = []

    def numpy_value(value):
        if isinstance(value, np.ndarray):
            return value.tolist()
        if isinstance(value, np.generic):
            return value.item()
        raise TypeError("unsupported diagnostic payload")

    for image_id, source in sources.items():
        started = perf_counter()
        row = {"image_id": image_id, "source_sha256": sha256(source).hexdigest()}
        try:
            result = extract_features(
                preprocess_image(source).rgb, profile=profile, registrations=registrations
            )
            masks = {}
            for key, mask in result.masks.items():
                name = f"{Path(image_id).stem}-{key}.png"
                image = Image.fromarray(mask.astype(np.uint8) * 255)
                image.save(destination / name)
                masks[key] = {
                    "path": name,
                    "sha256": sha256((destination / name).read_bytes()).hexdigest(),
                    "pixels": int(mask.sum()),
                }
            known = [
                result.masks[key]
                for key in ("trunk", "canopy", "branch", "root")
                if key in result.masks
            ]
            overlaps = {
                region: sum(int((result.masks[region] & tree).sum()) for tree in known)
                for region in ("ground", "background")
                if region in result.masks
            }
            if any(overlaps.values()):
                raise ValueError("context contains known A/B/C tree pixels")
            if not np.isfinite(result.values).all():
                raise ValueError("nonfinite extracted values")
            row.update(
                status="completed_runtime_only",
                raw=result.values.tolist(),
                valid=result.valid.tolist(),
                components={
                    group.value: asdict(state) for group, state in result.components.items()
                },
                diagnostics=dict(result.diagnostics),
                masks=masks,
                known_tree_overlap=overlaps,
            )
        except Exception as error:
            row.update(status="failed_runtime", error_type=type(error).__name__)
        row["seconds"] = perf_counter() - started
        (destination / f"{Path(image_id).stem}-trace.json").write_text(
            json.dumps(row, indent=2, allow_nan=False, default=numpy_value), encoding="utf-8"
        )
        rows.append(row)
    completed = [row for row in rows if row["status"] == "completed_runtime_only"]
    report = {
        "mode": "actual_abc_development_rehearsal",
        "quality_gate": "NOT_ASSESSED",
        "profile_identity": profile.identity,
        "profile_kind": kind.value,
        "producer_ref": producer_ref,
        "cases": len(rows),
        "runtime_completed": len(completed),
        "runtime_failures": len(rows) - len(completed),
        "component_states": {
            group.value: dict(
                Counter(row["components"][group.value]["status"] for row in completed)
            )
            for group in FeatureGroup
        },
        "valid_counts": np.sum([row["valid"] for row in completed], axis=0).tolist()
        if completed
        else [0] * 38,
        "median_seconds_including_io": float(np.median([row["seconds"] for row in rows])),
        "tuning_rounds": 0,
        "algorithm_improvement_round": 3
        if robust_root_search
        else 1
        if estimated_root_fallback or estimated_ground
        else 0,
        "production_approval": False,
    }
    (destination / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--fixture", action="store_true")
    modes.add_argument("--init-protocols", type=Path, metavar="NEW_DIRECTORY")
    modes.add_argument("--validate-protocol", type=Path)
    modes.add_argument("--protocol", type=Path, help="Frozen real retrieval protocol")
    modes.add_argument("--init-annotations", type=Path, metavar="NEW_DIRECTORY")
    modes.add_argument("--serve-annotations", type=Path, metavar="PROJECT_JSON")
    modes.add_argument("--check-annotations", type=Path, metavar="PROJECT_JSON")
    modes.add_argument("--development-components", type=Path, metavar="PROJECT_JSON")
    modes.add_argument("--prepare-mask-protocol", type=Path, metavar="PROJECT_JSON")
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--runtime-output", type=Path, metavar="NEW_DIRECTORY")
    parser.add_argument("--estimated-root-fallback", action="store_true")
    parser.add_argument("--estimated-ground", action="store_true")
    parser.add_argument("--robust-root-search", action="store_true")
    parser.add_argument(
        "--producer-ref", help="Published B producer commit for a development rehearsal"
    )
    parser.add_argument("--annotation-images", nargs="+", help="Explicit development image IDs")
    parser.add_argument("--selection-ref", help="Development selection provenance; not an approval")
    parser.add_argument("--prediction-run", type=Path)
    parser.add_argument("--prediction-checkpoint")
    parser.add_argument("--mask-protocol-directory", type=Path)
    modes.add_argument(
        "--segmentation", type=Path, help="Frozen offline prediction/reference manifest"
    )
    parser.add_argument("--backend", help="Explicit local module:factory for M2/M3")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--comparisons", action="store_true", help="Fixed fixture ablations and weights"
    )
    args = parser.parse_args()
    if (
        args.estimated_root_fallback or args.estimated_ground or args.robust_root_search
    ) and not args.development_components:
        parser.error("estimated/robust component options require --development-components")
    if args.robust_root_search and not args.estimated_root_fallback:
        parser.error("--robust-root-search requires --estimated-root-fallback")
    if args.annotation_images and (not args.init_annotations or not args.selection_ref):
        parser.error("custom annotation images require --init-annotations and --selection-ref")
    if args.comparisons and not args.fixture:
        parser.error("--comparisons is fixture-only; freeze real comparison profiles independently")
    if args.serve_annotations:
        with annotation_server(args.serve_annotations, args.port) as server:
            print(f"Human annotation editor: http://127.0.0.1:{server.server_port}", flush=True)
            print(
                "Original images only; no automatic reference labels. Press Ctrl+C to stop.",
                flush=True,
            )
            server.serve_forever()
        return
    if args.development_components:
        if not args.runtime_output or not args.producer_ref:
            parser.error("development components require --runtime-output and --producer-ref")
        report = run_development_components(
            args.development_components,
            args.runtime_output,
            args.producer_ref,
            estimated_root_fallback=args.estimated_root_fallback,
            estimated_ground=args.estimated_ground,
            robust_root_search=args.robust_root_search,
        )
    elif args.check_annotations:
        report = inspect_annotation_project(args.check_annotations)
    elif args.prepare_mask_protocol:
        if not all((args.prediction_run, args.prediction_checkpoint, args.mask_protocol_directory)):
            parser.error(
                "mask protocols require prediction run, checkpoint and new output directory"
            )
        report = prepare_mask_protocol(
            args.prepare_mask_protocol,
            args.prediction_run,
            args.mask_protocol_directory,
            args.prediction_checkpoint,
        )
    elif args.init_annotations:
        kwargs = {"image_ids": tuple(args.annotation_images)} if args.annotation_images else {}
        path = create_annotation_project(
            Path(__file__).resolve().parents[1],
            args.init_annotations,
            selection_ref=args.selection_ref,
            **kwargs,
        )
        report = {"status": "DRAFT_NO_HUMAN_LABELS_YET", "project": str(path)}
    elif args.init_protocols:
        report = write_protocol_templates(args.init_protocols)
    elif args.validate_protocol:
        loaded = load_retrieval_protocol(args.validate_protocol)
        report = {
            "status": "INPUTS_VERIFIED",
            "quality_gate": "NOT_ASSESSED",
            "mode": loaded["protocol"]["mode"],
            "protocol_sha256": loaded["protocol_sha256"],
            "queries": len(loaded["cases"]),
            "gallery": len(loaded["gallery_hashes"]),
            "all_group_identities_known": loaded["all_group_identities_known"],
        }
    elif args.segmentation:
        report = evaluate_segmentation_manifest(args.segmentation)
    elif args.protocol:
        backend = load_backend(args.backend)
        if backend is None:
            parser.error("real evaluation requires a configured M2/M3 backend")
        report = evaluate_frozen_protocol(args.protocol, backend)
    else:
        report = _fixture_report(args.comparisons)
    encoded = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        # Never replace a frozen result from an earlier run.
        with args.output.open("x", encoding="utf-8") as output:
            output.write(encoded + "\n")
    print(encoded)


def _fixture_report(comparisons):
    gallery = FixtureGallery()
    # Synthetic relevance rule fixed before scoring: size within 4 of the query size 25.
    relevant = {"tree-22", "tree-28"}
    cases = [EvaluationCase("unseen-fixture-25", fixture_png(25), frozenset(relevant))]
    hashes = {sha256(image).hexdigest() for image in gallery.images.values()}
    report = evaluate_queries(
        cases,
        extract=gallery.extract,
        gallery=gallery.records,
        profile=gallery.profile,
        gallery_hashes=hashes,
    )
    report["mode"] = "synthetic_fixture"
    if comparisons:
        # Fixed before evaluation; these are arithmetic demonstrations, not tuning
        # or production settings. Each alternative keeps both morphology groups.
        alternatives = {
            "without_root": (0.5, 0.45, 0, 0, 0.05),
            "without_context": (0.475, 0.425, 0, 0.1, 0),
            "trunk_canopy": (0.55, 0.45, 0, 0, 0),
            "trunk_priority": (0.6, 0.25, 0, 0.1, 0.05),
            "canopy_priority": (0.25, 0.6, 0, 0.1, 0.05),
        }
        report["comparisons"] = {
            name: evaluate_queries(
                cases,
                extract=gallery.extract,
                gallery=gallery.records,
                profile=replace(gallery.profile, profile_id=f"fixture-{name}-v1", weights=weights),
                gallery_hashes=hashes,
            )
            for name, weights in alternatives.items()
        }
    return report


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(f"BLOCKED ({type(error).__name__}): {error}") from None
