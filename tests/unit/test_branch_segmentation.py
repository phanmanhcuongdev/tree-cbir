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
from tree_cbir.segmentation.branch import BranchSegmentationConfig, observe_branch
from tree_cbir.segmentation.canopy import CanopySegmentationConfig, observe_canopy


def _trunk_result(scene):
    return ComponentResult(
        scene.trunk,
        FEATURE_IDS[TRUNK],
        np.zeros(9, dtype=np.float64),
        np.zeros(9, dtype=bool),
    )


def test_branch_mask_and_skeleton_use_the_selected_canopy_roi(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    canopy_version = AlgorithmVersion("canopy-hsv", "1", "branch-fixture-v1")
    branch_version = AlgorithmVersion("branch-hsv-skeleton", "1", "branch-fixture-v1")
    canopy = observe_canopy(
        scene.rgb,
        ComponentInputs(trunk=scene.trunk),
        version=canopy_version,
        config=CanopySegmentationConfig(),
    )
    result = observe_branch(
        scene.rgb,
        ComponentInputs(trunk=scene.trunk, canopy=canopy.segmentation),
        version=branch_version,
        config=BranchSegmentationConfig(),
    )

    roi = canopy.segmentation.result.masks["canopy_roi"]
    branch = result.segmentation.result.masks["branch"]
    skeleton = result.segmentation.geometry.skeleton.value
    assert result.segmentation.state.status == SegmentationStatus.PARTIAL
    assert branch.any() and skeleton.any()
    assert not np.any(branch & ~roi)
    assert not np.any(skeleton & ~branch)
    np.testing.assert_array_equal(result.segmentation.geometry.canopy_roi_used, roi)
    assert result.valid.all()
    assert result.values[0] == np.count_nonzero(branch) / np.count_nonzero(roi)
    assert result.values[1] > 0
    assert result.values[2] >= 1


def test_untrusted_fallback_roi_keeps_branch_candidates_but_invalidates_metrics(
    synthetic_tree_factory,
):
    scene = synthetic_tree_factory(trunk_case="missing")
    canopy_version = AlgorithmVersion("canopy-hsv", "1", "fallback-branch-v1")
    branch_version = AlgorithmVersion("branch_hsv_skeleton", "1", "fallback-branch-v1")
    canopy = observe_canopy(scene.rgb, ComponentInputs(), version=canopy_version)
    result = observe_branch(
        scene.rgb,
        ComponentInputs(canopy=canopy.segmentation),
        version=branch_version,
    )

    assert result.segmentation.result.masks["branch"].any()
    assert result.segmentation.geometry.canopy_roi_used is not None
    assert not result.valid.any()
    assert result.diagnostics["roi_source"] == "uncalibrated_trunk_independent_fallback"


def test_no_wood_pixels_are_unknown_not_confirmed_absent(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    rgb = scene.rgb.copy()
    rgb[scene.branch.result.masks["branch"]] = (140, 190, 220)
    canopy_version = AlgorithmVersion("canopy-hsv", "1", "branch-empty-v1")
    branch_version = AlgorithmVersion("branch-hsv-skeleton", "1", "branch-empty-v1")
    canopy = observe_canopy(
        rgb,
        ComponentInputs(trunk=scene.trunk),
        version=canopy_version,
    )
    result = observe_branch(
        rgb,
        ComponentInputs(trunk=scene.trunk, canopy=canopy.segmentation),
        version=branch_version,
    )

    assert result.segmentation.state.status == SegmentationStatus.UNCERTAIN
    assert not result.segmentation.result.masks["branch"].any()
    assert not result.valid.any()


def test_registered_branch_observation_matches_shared_roi(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    kind = ExtractionProfileKind.FIXTURE
    trunk_version = scene.trunk.state.version
    canopy_version = AlgorithmVersion("canopy-hsv", "1", "branch-extractor-fixture-v1")
    branch_version = AlgorithmVersion("branch-hsv-skeleton", "1", "branch-extractor-fixture-v1")
    profile = ExtractionProfile(
        "canopy-branch-fixture",
        "1",
        kind,
        {
            FeatureGroup.TRUNK: trunk_version,
            FeatureGroup.CANOPY: canopy_version,
            FeatureGroup.BRANCH: branch_version,
        },
    )

    def canopy_operation(rgb, inputs):
        return observe_canopy(
            rgb,
            inputs,
            version=canopy_version,
            config=CanopySegmentationConfig(),
        )

    def branch_operation(rgb, inputs):
        assert inputs.canopy_roi is not None
        return observe_branch(
            rgb,
            inputs,
            version=branch_version,
            config=BranchSegmentationConfig(),
        )

    result = extract_features(
        scene.rgb,
        profile=profile,
        component_results=(_trunk_result(scene),),
        registrations=(
            ComponentRegistration(FeatureGroup.CANOPY, canopy_version, kind, canopy_operation),
            ComponentRegistration(FeatureGroup.BRANCH, branch_version, kind, branch_operation),
        ),
    )

    assert result.valid[9:20].all()
    assert result.components[FeatureGroup.BRANCH].status == SegmentationStatus.PARTIAL
    assert result.diagnostics[FeatureGroup.BRANCH]["features"]["shared_canopy_roi"] == "matched"
