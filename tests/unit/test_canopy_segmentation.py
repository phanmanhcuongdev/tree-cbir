import numpy as np

from tree_cbir.component_contracts import ComponentResult
from tree_cbir.config import FEATURE_IDS, TRUNK, FeatureGroup
from tree_cbir.extractor import ComponentInputs, ComponentRegistration, extract_features
from tree_cbir.models import (
    AlgorithmVersion,
    ExtractionProfile,
    ExtractionProfileKind,
    SegmentationStatus,
)
from tree_cbir.segmentation.canopy import CanopySegmentationConfig, observe_canopy


def _trunk_result(scene):
    return ComponentResult(
        scene.trunk,
        FEATURE_IDS[TRUNK],
        np.zeros(9, dtype=np.float64),
        np.zeros(9, dtype=bool),
    )


def test_measured_trunk_roi_produces_foliage_mask_and_features(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    version = AlgorithmVersion("canopy-hsv", "1", "fixture-trunk-roi-v1")
    result = observe_canopy(
        scene.rgb,
        ComponentInputs(trunk=scene.trunk),
        version=version,
        config=CanopySegmentationConfig(),
    )

    roi = result.segmentation.result.masks["canopy_roi"]
    foliage = result.segmentation.result.masks["canopy"]
    assert result.segmentation.state.status == SegmentationStatus.PARTIAL
    assert roi.any() and foliage.any()
    assert not np.any(foliage & ~roi)
    assert result.segmentation.result.diagnostics["roi_source"] == "measured_trunk_upper"
    upper = scene.trunk.geometry.upper
    assert upper is not None and upper.value is not None
    roi_bottom = int(np.floor(upper.value[1])) + 1
    assert roi[:roi_bottom, :].all()
    assert not roi[roi_bottom:, :].any()
    assert result.valid.all()
    assert result.values[0] == np.count_nonzero(foliage) / np.count_nonzero(roi)


def test_trunk_independent_roi_is_not_trusted_without_corroboration(synthetic_tree_factory):
    scene = synthetic_tree_factory(trunk_case="missing")
    version = AlgorithmVersion("canopy-hsv", "1", "fallback-untrusted-v1")
    result = observe_canopy(scene.rgb, ComponentInputs(), version=version)

    assert result.segmentation.state.status == SegmentationStatus.PARTIAL
    assert result.segmentation.result.diagnostics["roi_source"] == (
        "uncalibrated_trunk_independent_fallback"
    )
    assert result.segmentation.result.masks["canopy"].any()
    assert not result.valid.any()


def test_corroborated_fixture_fallback_is_explicitly_observed(synthetic_tree_factory):
    scene = synthetic_tree_factory(trunk_case="missing")
    version = AlgorithmVersion("canopy-hsv", "1", "fallback-fixture-v1")
    config = CanopySegmentationConfig(fallback_roi_corroborated=True)
    result = observe_canopy(scene.rgb, ComponentInputs(), version=version, config=config)

    assert result.segmentation.state.status == SegmentationStatus.PARTIAL
    assert result.segmentation.result.diagnostics["roi_source"] == (
        "corroborated_trunk_independent_fallback"
    )
    assert result.valid.all()


def test_empty_threshold_mask_remains_unknown_not_confirmed_absent(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    rgb = scene.rgb.copy()
    rgb[scene.canopy.result.masks["canopy"]] = (140, 190, 220)
    version = AlgorithmVersion("canopy-hsv", "1", "empty-is-unknown-v1")
    result = observe_canopy(
        rgb,
        ComponentInputs(trunk=scene.trunk),
        version=version,
    )

    assert result.segmentation.state.status == SegmentationStatus.UNCERTAIN
    assert not result.segmentation.result.masks["canopy"].any()
    assert not result.valid.any()


def test_registered_canopy_observation_receives_trunk_and_assembles(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    kind = ExtractionProfileKind.FIXTURE
    trunk_version = scene.trunk.state.version
    canopy_version = AlgorithmVersion("canopy-hsv", "1", "extractor-fixture-v1")
    config = CanopySegmentationConfig()
    profile = ExtractionProfile(
        "canopy-fixture",
        "1",
        kind,
        {FeatureGroup.TRUNK: trunk_version, FeatureGroup.CANOPY: canopy_version},
    )

    def operation(rgb, inputs):
        assert inputs.trunk.geometry.upper == scene.trunk.geometry.upper
        return observe_canopy(rgb, inputs, version=canopy_version, config=config)

    result = extract_features(
        scene.rgb,
        profile=profile,
        component_results=(_trunk_result(scene),),
        registrations=(
            ComponentRegistration(FeatureGroup.CANOPY, canopy_version, kind, operation),
        ),
    )

    assert result.valid[9:17].all()
    assert result.masks["canopy"].any()
    assert result.diagnostics[FeatureGroup.CANOPY]["features"]["roi_source"] == (
        "measured_trunk_upper"
    )
