"""Human annotation workflow tested only with synthetic images/manual polygon fixtures."""

import csv
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from runpy import run_path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pytest
from PIL import Image

from tree_cbir.segmentation.root_annotation import (
    annotation_image_bytes,
    create_annotation_project,
    export_annotation_reference,
    inspect_annotation,
    inspect_annotation_project,
    latest_annotation_draft,
    load_annotation_project,
    reference_masks,
    save_annotation_draft,
    validate_annotation,
)


@pytest.fixture
def project(tmp_path):
    repo = tmp_path / "synthetic-repo"
    images = repo / "data/standardized"
    images.mkdir(parents=True)
    stream = BytesIO()
    Image.new("RGB", (768, 1024), (120, 190, 210)).save(stream, format="JPEG")
    source = stream.getvalue()
    (images / "fixture.jpg").write_bytes(source)
    manifest = repo / "outputs/preprocessing/standardization/standardization_manifest.csv"
    manifest.parent.mkdir(parents=True)
    with manifest.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["standardized_path", "output_sha256"])
        writer.writeheader()
        writer.writerow(
            {"standardized_path": "fixture.jpg", "output_sha256": sha256(source).hexdigest()}
        )
    path = create_annotation_project(repo, tmp_path / "manual-fixture-project", ("fixture.jpg",))
    return path, repo, source


def rectangle(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def manual_fixture():
    return {
        "metadata": {
            "author": "fixture-author",
            "reviewer": "fixture-reviewer",
            "date": "2026-12-03",
            "version": "synthetic-test-only-v1",
            "visibility": "visible",
            "independent": True,
            "reviewed": True,
            "inspected_root_region": True,
        },
        "polygons": {
            "root": [rectangle(10, 10, 11, 11)],
            "ground": [rectangle(20, 20, 29, 29)],
            "background": [rectangle(40, 40, 49, 49)],
            "root_review_roi": [rectangle(9, 9, 12, 12)],
        },
    }


def test_polygon_rasterization_preserves_unknown_pixels_and_root_tree_union():
    masks = reference_masks(manual_fixture())
    assert int(masks["root"].sum()) == 4
    assert int(masks["ground"].sum()) == 100
    np.testing.assert_array_equal(masks["tree"], masks["root"])
    assert masks["ignore_ground"][0, 0]
    assert not masks["ignore_ground"][20, 20]
    assert masks["ignore_root"][20, 20]
    assert not masks["ignore_root"][10, 10]


@pytest.mark.parametrize(
    "shape",
    [
        [[0, 0], [768, 0], [0, 1]],
        [[0, 0], [1, 1]],
        [[0, 0], [1, float("nan")], [1, 0]],
        [[0, 0], [1, 1], [2, 2]],
    ],
)
def test_invalid_manual_coordinates_are_rejected(shape):
    with pytest.raises(ValueError):
        validate_annotation({"metadata": {}, "polygons": {"root": [shape]}})


def test_absence_requires_inspection_and_labeled_roi_not_empty_output():
    data = manual_fixture()
    data["metadata"]["visibility"] = "confirmed_absent"
    with pytest.raises(ValueError, match="absence"):
        reference_masks(data)
    data["polygons"]["root"] = []
    data["polygons"]["root_review_roi"] = [rectangle(20, 20, 29, 29)]
    masks = reference_masks(data)
    assert not masks["root"].any() and int((~masks["ignore_root"]).sum()) == 100
    data["metadata"]["inspected_root_region"] = False
    with pytest.raises(ValueError, match="inspection"):
        reference_masks(data)


def test_overlaps_and_unreviewed_exports_are_blocked(project):
    path, _, _ = project
    data = manual_fixture()
    data["polygons"]["ground"] = [rectangle(9, 9, 12, 12)]
    with pytest.raises(ValueError, match="overlap"):
        reference_masks(data)
    data = manual_fixture()
    data["metadata"]["reviewed"] = False
    with pytest.raises(ValueError, match="review"):
        export_annotation_reference(path, "fixture.jpg", data)
    assert not list(path.parent.glob("case-*/reference-*"))


def test_drawing_check_locates_conflicts_without_changing_manual_geometry():
    data = manual_fixture()
    data["polygons"]["ground"] = [rectangle(9, 9, 12, 12)]
    original = json.dumps(data, sort_keys=True)
    checked = inspect_annotation(data)
    assert not checked["export_ready"] and "overlap" in checked["geometry_error"]
    assert checked["conflicts"] == [
        {
            "layers": ["tree", "ground"],
            "pixels": 4,
            "box": [10, 10, 12, 12],
            "components": 1,
            "boxes": [[10, 10, 12, 12]],
        }
    ]
    assert json.dumps(data, sort_keys=True) == original
    # Only the annotator's explicit uncertainty region removes conflicting support.
    data["polygons"]["ignore"] = [rectangle(10, 10, 11, 11)]
    data["metadata"]["visibility"] = "unknown"
    checked = inspect_annotation(data)
    assert not checked["conflicts"] and checked["export_ready"]
    assert data["polygons"]["root"]  # Checking never deletes any source polygon.


def test_drawing_check_reports_missing_review_and_root_roi_independently():
    data = manual_fixture()
    data["polygons"]["root_review_roi"] = []
    data["metadata"].update(author="", reviewer="", date="wrong", reviewed=False)
    checked = inspect_annotation(data)
    assert checked["missing_fields"] == ["author", "reviewer"]
    assert checked["missing_declarations"] == ["reviewed"]
    assert not checked["valid_date"] and not checked["export_ready"]
    assert "ROI" in checked["geometry_error"]
    assert not checked["without_positive_regions"]


def test_annotation_history_and_reference_export_never_freeze_or_replace_source(project):
    path, repo, source = project
    data = manual_fixture()
    first = save_annotation_draft(path, "fixture.jpg", data)
    original = first.read_bytes()
    data["metadata"]["notes"] = "manually revised synthetic fixture"
    second = save_annotation_draft(path, "fixture.jpg", data)
    assert first != second and first.read_bytes() == original
    assert (
        latest_annotation_draft(path, "fixture.jpg")["metadata"]["notes"]
        == data["metadata"]["notes"]
    )
    checked = inspect_annotation_project(path)
    assert checked["saved_images"] == 1 and checked["drafts_passing_export_checks"] == 1
    assert checked["quality_gate"] == "NOT_ASSESSED" and first.read_bytes() == original
    exported = export_annotation_reference(path, "fixture.jpg", data)
    reference = json.loads(exported.read_text(encoding="utf-8"))
    assert reference["status"] == "reference_draft_not_frozen" and reference["approval_ref"] is None
    assert reference["root"]["prediction"] is None
    assert reference["prediction_profile_id"] is None
    for name in ("root", "ground", "background"):
        mask_path = Path(reference[name]["reference"]["path"])
        assert sha256(mask_path.read_bytes()).hexdigest() == reference[name]["reference"]["sha256"]
        with Image.open(mask_path) as image:
            assert image.mode == "L" and image.size == (768, 1024)
    assert (repo / "data/standardized/fixture.jpg").read_bytes() == source
    assert load_annotation_project(path)["status"] == "draft"


def test_self_review_is_allowed_and_disclosed_without_relaxing_geometry(project):
    path, _, _ = project
    data = manual_fixture()
    data["metadata"]["reviewer"] = data["metadata"]["author"]
    reference = json.loads(export_annotation_reference(path, "fixture.jpg", data).read_text())
    assert reference["annotation"]["review_mode"] == "self_review"
    assert reference["status"] == "reference_draft_not_frozen"
    data["polygons"]["ground"] = [rectangle(9, 9, 12, 12)]
    with pytest.raises(ValueError, match="overlap"):
        export_annotation_reference(path, "fixture.jpg", data)


def test_actual_abc_runtime_preserves_inputs_and_excludes_b_tree_candidates(project, tmp_path):
    canopy = pytest.importorskip("tree_cbir.segmentation.canopy")
    if not hasattr(canopy, "observe_canopy"):
        pytest.skip("published B component APIs are not merged; actual ABC integration is blocked")
    path, _, source = project
    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    draft = save_annotation_draft(path, "fixture.jpg", manual_fixture())
    previous = draft.read_bytes()
    destination = tmp_path / "abc-runtime"
    report = api["run_development_components"](path, destination, "b" * 40)
    assert report["runtime_completed"] == 1 and report["runtime_failures"] == 0
    assert report["profile_kind"] == "fixture" and not report["production_approval"]
    trace = json.loads((destination / "fixture-trace.json").read_text(encoding="utf-8"))
    assert trace["known_tree_overlap"] == {"ground": 0, "background": 0}
    for group in ("canopy", "branch"):
        assert trace["components"][group]["status"] not in ("FAILED", "UNAVAILABLE")
    assert not any(trace["valid"][20:38])  # New masks do not confer quality acceptance.
    assert draft.read_bytes() == previous
    assert annotation_image_bytes(load_annotation_project(path), "fixture.jpg") == source
    with pytest.raises(FileExistsError):
        api["run_development_components"](path, destination, "b" * 40)


def test_case_whitelist_and_source_integrity_are_enforced(project):
    path, repo, _ = project
    metadata = load_annotation_project(path)
    with pytest.raises(ValueError, match="outside"):
        annotation_image_bytes(metadata, "../private.txt")
    (repo / "data/standardized/fixture.jpg").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        save_annotation_draft(path, "fixture.jpg", manual_fixture())


def test_replacement_project_records_provenance_and_preserves_existing_drafts(project, tmp_path):
    path, repo, _ = project
    draft = save_annotation_draft(path, "fixture.jpg", manual_fixture())
    preserved = draft.read_bytes()
    new_path = create_annotation_project(
        repo, tmp_path / "replacement", ("fixture.jpg",), selection_ref="synthetic-test-selection"
    )
    replacement = load_annotation_project(new_path)
    assert replacement["selection_ref"] == "synthetic-test-selection"
    assert "split_confirmation_pending" in replacement["selection"]
    assert replacement["status"] == "draft" and draft.read_bytes() == preserved
    assert latest_annotation_draft(new_path, "fixture.jpg") is None


def test_annotation_http_serves_only_originals_and_explicit_manual_actions(project):
    path, _, source = project
    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    server = api["annotation_server"](path, 0)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/api/image?id=fixture.jpg", timeout=5) as response:
            assert response.read() == source
        with urlopen(base + "/", timeout=5) as response:
            html = response.read().decode("utf-8")
            assert "canvas" in html and "prediction" not in html
        data = json.dumps({"image_id": "fixture.jpg", "annotation": manual_fixture()}).encode()
        headers = {"Content-Type": "application/json"}
        before = sorted(path.parent.rglob("*"))
        with urlopen(Request(base + "/api/check", data, headers), timeout=5) as response:
            checked = json.load(response)
            assert checked["export_ready"] and checked["conflicts"] == []
        assert sorted(path.parent.rglob("*")) == before  # Checking does not save/export.
        invalid = json.dumps({"image_id": "outside.jpg", "annotation": manual_fixture()}).encode()
        with pytest.raises(HTTPError):
            urlopen(Request(base + "/api/check", invalid, headers), timeout=5)
        with urlopen(Request(base + "/api/save", data, headers), timeout=5) as response:
            assert json.load(response)["status"] == "draft_not_frozen"
        with pytest.raises(HTTPError) as error:
            urlopen(
                Request(
                    base + "/api/export", data, {**headers, "Origin": "https://unrelated.example"}
                ),
                timeout=5,
            )
        assert error.value.code == 403
        with pytest.raises(HTTPError):
            urlopen(base + "/api/image?id=../private.txt", timeout=5)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_binding_requires_all_reviewed_references_and_preserves_missing_prediction_failure(
    project, tmp_path
):
    path, _, source = project
    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    predicted = tmp_path / "frozen-runtime"
    predicted.mkdir()
    image_hash = sha256(source).hexdigest()
    (predicted / "freeze.json").write_text(
        json.dumps(
            {
                "profile_identity": "fixture-prediction-run",
                "images": {"fixture.jpg": image_hash},
            }
        ),
        encoding="utf-8",
    )
    (predicted / "fixture-trace.json").write_text(
        json.dumps(
            {
                "source_sha256": image_hash,
                "masks": {},
                "components": {"root": {"status": "FAILED"}},
            }
        ),
        encoding="utf-8",
    )
    destination = tmp_path / "bound-protocol"
    with pytest.raises(ValueError, match="missing"):
        api["prepare_mask_protocol"](path, predicted, destination, "1" * 40)
    assert not destination.exists()
    export_annotation_reference(path, "fixture.jpg", manual_fixture())
    result = api["prepare_mask_protocol"](path, predicted, destination, "1" * 40)
    payload = json.loads(Path(result["protocol"]).read_text(encoding="utf-8"))
    assert payload["status"] == "draft" and payload["approval_ref"] is None
    assert payload["cases"][0]["root"]["prediction_state"] == "FAILED"
    assert payload["cases"][0]["root"]["prediction_mask_missing"]
    with Image.open(payload["cases"][0]["root"]["prediction"]["path"]) as mask:
        assert np.count_nonzero(mask) == 0
    changed = manual_fixture()
    changed["metadata"]["notes"] = "requires another review"
    save_annotation_draft(path, "fixture.jpg", changed)
    with pytest.raises(ValueError, match="changed since"):
        api["prepare_mask_protocol"](path, predicted, tmp_path / "stale-protocol", "1" * 40)
