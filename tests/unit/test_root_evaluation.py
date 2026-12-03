"""Offline quality arithmetic/provenance on hand-constructed fixtures only."""

import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from runpy import run_path

import numpy as np
import pytest
from PIL import Image

from tree_cbir.models import SegmentationStatus
from tree_cbir.services.retrieval import fixture_png


def runner():
    return run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))


@pytest.mark.parametrize("flag", ["--robust-root-search", "--estimated-ground"])
def test_component_flags_cannot_be_silently_ignored_in_other_modes(monkeypatch, flag):
    monkeypatch.setattr("sys.argv", ["evaluate.py", "--fixture", flag])
    with pytest.raises(SystemExit) as error:
        runner()["main"]()
    assert error.value.code == 2


def artifact(directory, name, data):
    (directory / name).write_bytes(data)
    return {"path": name, "sha256": sha256(data).hexdigest()}


def mask_artifact(directory, name, mask):
    stream = BytesIO()
    Image.fromarray(mask.astype(np.uint8) * 255).save(stream, format="PNG")
    return artifact(directory, name, stream.getvalue())


def test_independent_pixel_counts_ignore_and_undefined_denominators():
    metric = runner()["pixel_metrics"]
    truth = np.array([[True, True, False], [False, False, False]])
    prediction = np.array([[False, True, True], [False, False, False]])
    result = metric(prediction, truth)
    assert (result["tp"], result["fp"], result["fn"]) == (1, 1, 1)
    assert result["iou"] == pytest.approx(1 / 3)
    assert result["precision"] == result["recall"] == result["dice"] == 0.5
    ignore = np.zeros_like(truth)
    ignore[0, 2] = True
    assert metric(prediction, truth, ignore)["precision"] == 1
    empty = np.zeros_like(truth)
    assert all(metric(empty, empty)[key] is None for key in ("iou", "precision", "recall", "dice"))
    assert metric(empty, truth)["iou"] == 0 and metric(empty, truth)["precision"] is None
    with pytest.raises(ValueError, match="bool"):
        metric(prediction.astype(np.uint8), truth)


def segmentation_protocol(directory):
    reference = np.zeros((1024, 768), dtype=bool)
    reference[10, 10:14] = True
    predicted = np.zeros_like(reference)
    predicted[10, 12:16] = True
    ground = np.zeros_like(reference)
    ground[20, 10:14] = True
    background = np.zeros_like(reference)
    background[30, 10:14] = True
    ground_prediction = ground | reference
    background_prediction = background | ground
    tree_ref = mask_artifact(directory, "tree.png", reference)
    root_ref = mask_artifact(directory, "root.png", reference)
    root_pred = mask_artifact(directory, "root-prediction.png", predicted)
    empty_ref = mask_artifact(directory, "empty.png", np.zeros_like(reference))
    regions = {
        "ground": {
            "reference": mask_artifact(directory, "ground.png", ground),
            "prediction": mask_artifact(directory, "ground-prediction.png", ground_prediction),
        },
        "background": {
            "reference": mask_artifact(directory, "background.png", background),
            "prediction": mask_artifact(
                directory, "background-prediction.png", background_prediction
            ),
        },
    }
    cases = []
    for i, visibility in enumerate(("visible", "confirmed_absent", "unknown")):
        cases.append(
            {
                "image_id": f"fixture-{i}",
                "image": artifact(directory, f"image-{i}.png", fixture_png(20 + i)),
                "prediction_profile_id": "explicit-test-fixture",
                "prediction_code_checkpoint": "test-only",
                "annotation": {
                    "independent": True,
                    "author": "fixture-author",
                    "reviewer": "fixture-reviewer",
                    "date": "2026-12-03",
                    "tool": "hand-constructed-array",
                    "version": "fixture-v1",
                },
                "tree_reference": tree_ref,
                "root": {
                    "reference": root_ref if visibility == "visible" else empty_ref,
                    "prediction": root_pred,
                    "visibility": visibility,
                    "prediction_state": SegmentationStatus.PARTIAL.value,
                },
                **regions,
            }
        )
    return {
        "schema": "task-c-segmentation-v1",
        "status": "frozen",
        "mode": "synthetic_fixture",
        "split": "fixture",
        "protocol_id": "fixture-mask-math-v1",
        "annotation_guide": "hand-constructed-fixture-only-v1",
        "cases": cases,
    }


def test_quality_runner_keeps_abstentions_negatives_and_contamination(tmp_path):
    protocol = segmentation_protocol(tmp_path)
    path = tmp_path / "protocol.json"
    path.write_text(json.dumps(protocol), encoding="utf-8")
    report = runner()["evaluate_segmentation_manifest"](path)
    assert report["mode"] == "synthetic_fixture" and report["quality_gate"] == "NOT_ASSESSED"
    root = report["summary"]["root"]
    assert root["iou"]["count"] == 1 and root["iou"]["mean"] == pytest.approx(1 / 3)
    assert root["visible_detection_sensitivity"] == 0
    assert root["false_positive_pixels_on_verified_negatives"] == 4
    assert root["verified_negative_count"] == 1 and root["false_positive_image_rate"] == 1
    assert root["visibility_counts"]["visible/abstained"] == 1
    assert report["results"][2]["regions"]["root"]["pixels"] is None
    assert report["results"][0]["regions"]["ground"]["tree_contamination_pixels"] == 4
    assert report["results"][0]["ground_background_overlap_pixels"] == 4


def test_quality_runner_rejects_invalid_reference_provenance_and_checksums(tmp_path):
    evaluate = runner()["evaluate_segmentation_manifest"]
    protocol = segmentation_protocol(tmp_path)
    path = tmp_path / "protocol.json"
    protocol["cases"][0]["annotation"]["independent"] = False
    path.write_text(json.dumps(protocol), encoding="utf-8")
    with pytest.raises(ValueError, match="independent"):
        evaluate(path)
    protocol["cases"][0]["annotation"]["independent"] = True
    protocol["cases"][0]["root"]["prediction_state"] = SegmentationStatus.CONFIRMED_ABSENT.value
    path.write_text(json.dumps(protocol), encoding="utf-8")
    with pytest.raises(ValueError, match="positive"):
        evaluate(path)
    protocol["cases"][0]["root"]["prediction_state"] = SegmentationStatus.PARTIAL.value
    path.write_text(json.dumps(protocol), encoding="utf-8")
    (tmp_path / "root.png").write_bytes(b"modified-reference")
    with pytest.raises(ValueError, match="checksum"):
        evaluate(path)


def test_mask_quality_preserves_failed_positive_and_verified_absence_denominators(tmp_path):
    protocol = segmentation_protocol(tmp_path)
    empty = protocol["cases"][1]["root"]["reference"]
    protocol["cases"][0]["root"].update(
        prediction=empty, prediction_state=SegmentationStatus.FAILED.value
    )
    protocol["cases"][1]["root"].update(
        prediction=empty, prediction_state=SegmentationStatus.CONFIRMED_ABSENT.value
    )
    path = tmp_path / "protocol.json"
    path.write_text(json.dumps(protocol), encoding="utf-8")
    report = runner()["evaluate_segmentation_manifest"](path)
    root = report["summary"]["root"]
    assert root["iou"] == {"mean": 0, "count": 1}
    assert root["precision"]["count"] == 0
    assert root["visibility_counts"]["visible/failed"] == 1
    assert root["visibility_counts"]["confirmed_absent/absent"] == 1
    assert root["false_positive_image_rate"] == 0


def test_invalid_context_reference_and_duplicate_images_are_not_scored(tmp_path):
    api = runner()
    protocol = segmentation_protocol(tmp_path)
    path = tmp_path / "protocol.json"
    protocol["cases"][0]["ground"]["reference"] = protocol["cases"][0]["root"]["reference"]
    path.write_text(json.dumps(protocol), encoding="utf-8")
    with pytest.raises(ValueError, match="context reference"):
        api["evaluate_segmentation_manifest"](path)
    protocol["cases"][1]["image"] = protocol["cases"][0]["image"]
    path.write_text(json.dumps(protocol), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate segmentation"):
        api["evaluate_segmentation_manifest"](path)
