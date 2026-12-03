import numpy as np
import pytest

from tree_cbir.config import FeatureGroup
from tree_cbir.models import SegmentationStatus
from tree_cbir.segmentation.context import observe_context
from tree_cbir.segmentation.root_candidate import RootCandidateConfig, segment_root_candidate

CONFIG = RootCandidateConfig(4, 1, 4, 5)


def test_candidate_attaches_to_base_and_context_excludes_it(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    rgb = scene.rgb.copy()
    rgb[850:855, 430:438] = rgb[810, 384]  # Detached bark-colored distractor.
    root = segment_root_candidate(rgb, scene.trunk, CONFIG)
    mask = root.result.masks["root"]
    expected = scene.root.result.masks["root"] & ~scene.trunk.result.masks["trunk"]
    np.testing.assert_array_equal(mask, expected)
    assert root.state.status == SegmentationStatus.PARTIAL
    parts = {g: getattr(scene, g.value) for g in FeatureGroup if g != FeatureGroup.CONTEXT}
    parts[FeatureGroup.ROOT] = root
    ctx = observe_context(
        scene.context.result.masks["lower_roi"],
        parts,
        version=scene.context.state.version,
        roi_source="fixture",
        roi_reliable=True,
    )
    assert not any((mask & ctx.result.masks[k]).any() for k in ("ground", "background"))
    assert ctx.result.diagnostics["unresolved_components"] == ["root"]


@pytest.mark.parametrize("case", ["uncertain_base", "missing", "unreliable_width"])
def test_missing_geometry_abstains(synthetic_tree_factory, case):
    scene = synthetic_tree_factory(trunk_case=case)
    root = segment_root_candidate(scene.rgb, scene.trunk, CONFIG)
    assert root.state.status == SegmentationStatus.UNCERTAIN
    assert "root" not in root.result.masks


def test_no_matching_pixels_is_inconclusive(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    rgb = scene.rgb.copy()
    rgb[~scene.trunk.result.masks["trunk"]] = (255, 255, 255)
    root = segment_root_candidate(rgb, scene.trunk, CONFIG)
    assert root.state.status == SegmentationStatus.UNCERTAIN
    assert not root.result.masks["root"].any()


def test_present_but_uncertain_trunk_is_not_reported_as_missing(synthetic_tree_factory):
    from dataclasses import replace

    scene = synthetic_tree_factory()
    trunk = replace(
        scene.trunk, state=replace(scene.trunk.state, status=SegmentationStatus.UNCERTAIN)
    )
    result = segment_root_candidate(scene.rgb, trunk, CONFIG)
    assert result.result.diagnostics["reason"] == "unreliable_trunk"
    assert result.result.diagnostics["upstream_trunk_status"] == SegmentationStatus.UNCERTAIN.value
    assert result.state.status == SegmentationStatus.UNCERTAIN and not result.result.masks
    missing = segment_root_candidate(scene.rgb, None, CONFIG)
    assert missing.result.diagnostics["reason"] == "missing_trunk"
