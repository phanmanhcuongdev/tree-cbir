"""TA-03 checks for the Hybrid observation and component boundaries."""

from dataclasses import replace
from json import dumps

import numpy as np
import pytest

from tree_cbir.component_contracts import (
    ComponentResult,
    MeasurementQuality,
    TrunkGeometry,
    assemble_feature_groups,
)
from tree_cbir.config import FEATURE_IDS, ROOT, TRUNK, FeatureGroup
from tree_cbir.models import SegmentationStatus
from tree_cbir.segmentation import trunk_component
from tree_cbir.segmentation.trunk import TrunkSegmentation, segment_trunk
from tree_cbir.segmentation.trunk_component import (
    HYBRID_TRUNK_VERSION,
    extract_hybrid_trunk,
    segment_hybrid_trunk,
)
from tree_cbir.segmentation.trunk_measurements import measurements

MEASURED = MeasurementQuality.MEASURED
UNRELIABLE = MeasurementQuality.UNRELIABLE
UNAVAILABLE = MeasurementQuality.UNAVAILABLE
RELIABLE = SegmentationStatus.RELIABLE
UNCERTAIN = SegmentationStatus.UNCERTAIN


def legacy_trunk(mask, *, base=(384, 819), upper=(384, 450), status=RELIABLE):
    return TrunkSegmentation(
        mask,
        (372, 450, 24, 370),
        base,
        upper,
        614.4,
        0.82 if status == RELIABLE else 0.35,
        {"status": status.value, "expected_height_confidence": 0.0, "reason": None},
    )


def install_hybrid(monkeypatch, scene, source):
    def fake_hybrid(rgb, *, method):
        assert rgb is scene.rgb
        assert method == "hybrid"
        return source

    monkeypatch.setattr(trunk_component, "segment_trunk", fake_hybrid)


def assert_invalid(result):
    np.testing.assert_array_equal(result.values, np.zeros(9))
    assert not result.valid.any()
    assert result.segmentation.state.version == HYBRID_TRUNK_VERSION


def test_reliable_hybrid_observation_and_canonical_features(monkeypatch, synthetic_tree_factory):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"]
    source = legacy_trunk(mask)
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    observation = result.segmentation
    geometry = observation.geometry
    assert observation.group == FeatureGroup.TRUNK
    assert observation.state.status == RELIABLE
    assert observation.state.confidence == 0.82
    assert observation.state.version == HYBRID_TRUNK_VERSION
    assert observation.result.masks["trunk"] is mask

    assert isinstance(geometry, TrunkGeometry)
    assert geometry.bbox.value == (372, 450, 24, 370)
    assert geometry.base.value == (384, 819)
    assert geometry.upper.value == (384, 450)
    assert geometry.observed_height.value == 370
    assert geometry.width.value == 23
    assert measurements(source).median_width == 24
    assert geometry.centerline.value == tuple((383.5, row) for row in range(450, 820))
    for field in ("bbox", "base", "upper", "width", "observed_height", "centerline"):
        assert getattr(geometry, field).quality == MEASURED
    assert geometry.expected_height.quality == geometry.bark_color.quality == UNAVAILABLE
    assert geometry.expected_height.value is None and geometry.bark_color.value is None

    assert result.feature_ids == FEATURE_IDS[TRUNK]
    assert result.values.dtype == np.float64 and result.valid.dtype == bool
    np.testing.assert_allclose(result.values, [0, 0, 0, 0, 23 / 768, 0, 0, 1, 0], atol=1e-9)
    assert result.valid.tolist() == [False] * 4 + [True] * 5
    diag = observation.result.diagnostics
    assert diag["legacy_bbox_matches_mask"] is True
    assert diag["legacy_nominal_expected_height_px"] == 614.4
    assert diag["expected_height_status"] == "a01_pending_no_canonical_estimate"
    assert diag["bark_profile_status"] == "a02_pending_no_canonical_bark_profile"
    assert diag["geometry_sources"]["width"] == "visible_mask_median_outer_coordinate_span"
    assert result.diagnostics["invalid_features"]["X0"] == "missing_expected_height"
    assert result.diagnostics["invalid_features"]["X1"] == "bark_profile_unavailable"
    dumps({"segmentation": diag, "features": result.diagnostics}, allow_nan=False)

    found_centerline = segment_hybrid_trunk(scene.rgb).geometry.centerline
    assert found_centerline == geometry.centerline


def test_uncertain_nonempty_candidate_preserves_profile_and_blocks_features(
    monkeypatch, synthetic_tree_factory
):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"]
    source = legacy_trunk(mask, status=UNCERTAIN)
    source = replace(source, confidence=0.99)
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    assert_invalid(result)
    observation = result.segmentation
    assert observation.state.status == UNCERTAIN
    assert observation.state.confidence == 0.99
    assert observation.result.masks["trunk"] is mask
    assert observation.geometry.base.quality == UNRELIABLE
    assert observation.geometry.upper.quality == UNRELIABLE
    assert observation.geometry.width.quality == UNRELIABLE
    assert observation.geometry.centerline.quality == UNRELIABLE
    assert set(result.diagnostics["invalid_features"].values()) == {"unreliable_mask"}


def test_empty_hybrid_mask_is_uncertain_and_supplies_no_geometry(
    monkeypatch, synthetic_tree_factory
):
    scene = synthetic_tree_factory()
    mask = np.zeros(scene.rgb.shape[:2], dtype=bool)
    source = replace(
        legacy_trunk(mask, base=None, upper=None, status=UNCERTAIN),
        bbox=None,
        diagnostics={"status": UNCERTAIN.value, "reason": "no persistent contrasting band"},
    )
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    assert_invalid(result)
    observation = result.segmentation
    assert observation.state.status == UNCERTAIN
    assert not observation.result.masks["trunk"].any()
    assert observation.geometry is None
    assert observation.result.diagnostics["legacy_reason"] == "no persistent contrasting band"
    assert result.diagnostics["invalid_features"]["X0"] == "empty_hybrid_detection"


@pytest.mark.parametrize(
    ("bad_output", "reason"),
    [
        ("wrong_shape", "invalid_hybrid_mask"),
        ("wrong_dtype", "invalid_hybrid_mask"),
        ("empty_reliable", "reliable_hybrid_has_empty_mask"),
        ("unknown_status", "unexpected_hybrid_status"),
        ("implied_absence", "unexpected_hybrid_status"),
    ],
)
def test_rejected_backend_output_contains_no_observation(
    monkeypatch, synthetic_tree_factory, bad_output, reason
):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"]
    source = legacy_trunk(mask)
    match bad_output:
        case "wrong_shape":
            source = replace(source, mask=mask[1:])
        case "wrong_dtype":
            source = replace(source, mask=mask.astype(np.uint8))
        case "empty_reliable":
            source = replace(source, mask=np.zeros_like(mask))
        case "unknown_status":
            source = replace(source, diagnostics={"status": "unrecognized"})
        case "implied_absence":
            source = replace(source, diagnostics={"status": SegmentationStatus.CONFIRMED_ABSENT})
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    assert_invalid(result)
    assert result.segmentation.state.status == SegmentationStatus.FAILED
    assert not result.segmentation.result.masks
    assert result.segmentation.geometry is None
    assert result.segmentation.result.diagnostics["reason"] == reason
    assert set(result.diagnostics["invalid_features"].values()) == {reason}


def test_backend_exception_isolated_and_bad_input_is_rejected(monkeypatch, synthetic_tree_factory):
    scene = synthetic_tree_factory()

    def broken_backend(rgb, *, method):
        raise RuntimeError("test backend interruption")

    monkeypatch.setattr(trunk_component, "segment_trunk", broken_backend)
    result = extract_hybrid_trunk(scene.rgb)
    assert_invalid(result)
    assert result.segmentation.state.status == SegmentationStatus.FAILED
    assert result.segmentation.result.diagnostics["reason"] == "RuntimeError"
    assert result.segmentation.geometry is None
    with pytest.raises(ValueError, match="canonical RGB"):
        extract_hybrid_trunk(scene.rgb[:, 1:])
    with pytest.raises(ValueError, match="canonical RGB"):
        segment_hybrid_trunk(scene.rgb.astype(float))


@pytest.mark.parametrize(
    ("base", "quality", "reason"),
    [
        (None, UNAVAILABLE, "missing_legacy_endpoint"),
        ((-5, 819), UNAVAILABLE, "legacy_endpoint_outside_grid"),
        ((384, 9999), UNAVAILABLE, "legacy_endpoint_outside_grid"),
        ((float("nan"), 819), UNAVAILABLE, "invalid_legacy_endpoint"),
        ((700, 819), UNRELIABLE, "legacy_endpoint_not_supported_by_mask"),
        ((384, 818), UNRELIABLE, "legacy_endpoint_not_supported_by_mask"),
    ],
)
def test_missing_or_bad_base_preserves_independent_measured_fields(
    monkeypatch, synthetic_tree_factory, base, quality, reason
):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"]
    source = replace(legacy_trunk(mask, base=base), bbox=(0, 0, 0, 0))
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    observation = result.segmentation
    assert observation.state.status == SegmentationStatus.PARTIAL
    assert observation.geometry.base.quality == quality
    assert observation.geometry.upper.quality == MEASURED
    assert observation.geometry.observed_height.quality == UNRELIABLE
    assert observation.geometry.bbox.value == (372, 450, 24, 370)
    assert observation.geometry.width.quality == MEASURED
    assert observation.result.diagnostics["legacy_bbox_matches_mask"] is False
    assert observation.result.diagnostics["base_reason"] == reason
    assert result.valid.tolist() == [False] * 4 + [True, True, False, False, False]


def test_missing_upper_keeps_base_for_root_and_gates_height(monkeypatch, synthetic_tree_factory):
    scene = synthetic_tree_factory()
    install_hybrid(monkeypatch, scene, legacy_trunk(scene.trunk.result.masks["trunk"], upper=None))
    result = extract_hybrid_trunk(scene.rgb)
    assert result.segmentation.state.status == SegmentationStatus.PARTIAL
    assert result.segmentation.geometry.base.quality == MEASURED
    assert result.segmentation.geometry.upper.quality == UNAVAILABLE
    assert result.segmentation.geometry.observed_height.quality == UNRELIABLE
    assert not result.valid[6:].any()


def test_missing_or_nonfinite_confidence_is_not_used_as_geometric_evidence(
    monkeypatch, synthetic_tree_factory
):
    scene = synthetic_tree_factory()
    source = replace(
        legacy_trunk(scene.trunk.result.masks["trunk"]),
        confidence=float("nan"),
        expected_height=float("inf"),
    )
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    assert result.segmentation.state.status == RELIABLE
    assert result.segmentation.state.confidence is None
    assert (
        result.segmentation.result.diagnostics["confidence_reason"] == "invalid_legacy_confidence"
    )
    assert result.segmentation.result.diagnostics["legacy_nominal_expected_height_px"] is None
    assert result.segmentation.geometry.observed_height.quality == MEASURED
    assert not result.valid[0]
    dumps(result.segmentation.result.diagnostics, allow_nan=False)


def test_occlusion_preserves_supported_rows_and_invalidates_unobservable_topology(
    monkeypatch, synthetic_tree_factory
):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"].copy()
    mask[686:731] = False
    install_hybrid(monkeypatch, scene, legacy_trunk(mask))
    result = extract_hybrid_trunk(scene.rgb)
    observation = result.segmentation
    assert observation.state.status == SegmentationStatus.PARTIAL
    assert not observation.result.masks["trunk"][686:731].any()
    assert observation.geometry.observed_height.value == 370
    assert observation.geometry.observed_height.quality == MEASURED
    assert len(observation.geometry.centerline.value) == 325
    assert result.diagnostics["supported_row_count"] == 325
    assert result.valid.tolist() == [False] * 4 + [True, True, True, True, False]
    assert result.values[7] == 1 and result.values[8] == 0


def test_vertical_clipping_keeps_unclipped_width_but_invalidates_base_and_extent(
    monkeypatch, synthetic_tree_factory
):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"].copy()
    mask[820:, 372:396] = True
    install_hybrid(monkeypatch, scene, legacy_trunk(mask, base=(384, 1023)))
    result = extract_hybrid_trunk(scene.rgb)
    observation = result.segmentation
    assert observation.state.status == SegmentationStatus.PARTIAL
    assert observation.geometry.base.quality == UNRELIABLE
    assert observation.geometry.observed_height.quality == UNRELIABLE
    assert observation.geometry.width.quality == MEASURED
    assert observation.result.diagnostics["base_reason"] == "endpoint_at_image_border"
    assert result.valid.tolist() == [False] * 4 + [True, True, False, False, False]


@pytest.mark.parametrize(
    ("case", "expected_x22"),
    [("measured", True), ("side_clipped", False), ("uncertain", False), ("one_column", False)],
)
def test_downstream_consumes_quality_and_gates_x22_in_shared_assembler(
    monkeypatch, synthetic_tree_factory, case, expected_x22
):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"].copy()
    source = legacy_trunk(mask)
    if case == "side_clipped":
        mask[620:625, 0:375] = True
    elif case == "uncertain":
        source = legacy_trunk(mask, status=UNCERTAIN)
    elif case == "one_column":
        mask[:] = False
        mask[450:820, 384] = True
    install_hybrid(monkeypatch, scene, source)
    result = extract_hybrid_trunk(scene.rgb)
    geometry = result.segmentation.geometry
    root = ComponentResult(
        scene.root, FEATURE_IDS[ROOT], np.ones(6, dtype=np.float64), np.ones(6, dtype=bool)
    )
    assembled = assemble_feature_groups((root, result))
    assert bool(assembled.valid[22]) is expected_x22
    assert assembled.valid[23]
    assert assembled.components[FeatureGroup.TRUNK].version == HYBRID_TRUNK_VERSION
    assert np.isfinite(assembled.values).all()
    if case == "measured":
        assert geometry.bbox.quality == geometry.upper.quality == MEASURED
        assert geometry.base.quality == geometry.width.quality == MEASURED
        assert geometry.width.value > 0
        assert geometry.expected_height.quality == UNAVAILABLE
    elif case == "side_clipped":
        assert result.segmentation.state.status == SegmentationStatus.PARTIAL
        assert geometry.width.quality == UNRELIABLE
        assert geometry.base.quality == MEASURED
        assert result.diagnostics["supported_row_count"] == 365
        assert result.valid[7] and not result.valid[8]
    elif case == "uncertain":
        assert geometry.bbox.quality == geometry.upper.quality == UNRELIABLE
        assert geometry.base.quality == UNRELIABLE
    else:
        assert geometry.width.quality == MEASURED
        assert geometry.width.value == 0 and result.valid[4]


def test_real_hybrid_backend_replay_uses_same_mask_and_leaves_rgb_untouched(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    original = scene.rgb.copy()
    frozen = segment_trunk(scene.rgb, method="hybrid")
    result = extract_hybrid_trunk(scene.rgb)
    assert result.segmentation.state.status in (RELIABLE, UNCERTAIN, SegmentationStatus.PARTIAL)
    np.testing.assert_array_equal(result.segmentation.result.masks["trunk"], frozen.mask)
    np.testing.assert_array_equal(scene.rgb, original)
    assert result.segmentation.state.version == HYBRID_TRUNK_VERSION
