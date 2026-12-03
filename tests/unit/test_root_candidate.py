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


def test_estimated_search_retains_uncertainty_and_does_not_modify_upstream(synthetic_tree_factory):
    from dataclasses import replace

    from tree_cbir.component_contracts import MeasurementQuality
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig

    scene = synthetic_tree_factory()
    trunk = replace(
        scene.trunk, state=replace(scene.trunk.state, status=SegmentationStatus.UNCERTAIN)
    )
    original = trunk.result.masks["trunk"].copy()
    roots = segment_root_candidate(
        scene.rgb, trunk, CONFIG, estimated_fallback=EstimatedRootConfig()
    )
    assert roots.state.status == SegmentationStatus.PARTIAL
    assert (roots.result.masks["root"] & scene.root.result.masks["root"]).any()
    assert roots.geometry.roi_quality == MeasurementQuality.ESTIMATED
    assert roots.result.diagnostics["estimated_geometry"]["quality"] == "estimated"
    assert roots.result.diagnostics["roi_source"] == "estimated_visible_trunk_component"
    np.testing.assert_array_equal(trunk.result.masks["trunk"], original)
    assert trunk.geometry == scene.trunk.geometry


def test_estimated_base_rejects_empty_sparse_and_overwide_masks():
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig, estimate_visible_base

    config = EstimatedRootConfig()
    mask = np.zeros((1024, 768), dtype=bool)
    assert estimate_visible_base(mask, config) is None
    mask[700, 384] = True
    assert estimate_visible_base(mask, config) is None
    mask[100:900, 100:600] = True
    assert estimate_visible_base(mask, config) is None
    for kwargs in (
        {"min_component_pixels": 0},
        {"base_band_fraction": float("nan")},
        {"max_width_fraction": 2},
        {"min_band_rows": True},
    ):
        with pytest.raises(ValueError):
            EstimatedRootConfig(**kwargs)


def test_robust_search_covers_lateral_roots_and_rejects_detached_color_patch(
    synthetic_tree_factory,
):
    from dataclasses import replace

    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig
    from tree_cbir.segmentation.root_search import RobustRootSearchConfig

    scene = synthetic_tree_factory()
    trunk = replace(
        scene.trunk, state=replace(scene.trunk.state, status=SegmentationStatus.UNCERTAIN)
    )
    stem = scene.trunk.result.masks["trunk"]
    base_x, base_y = scene.trunk.geometry.base.value
    x, y = int(base_x), int(base_y)
    rgb = scene.rgb.copy()
    bark = rgb[np.nonzero(stem)[0][-1], np.nonzero(stem)[1][-1]].copy()
    rgb[y + 1 : y + 6, 80 : x + 1] = bark
    rgb[y + 30 : y + 35, 650:660] = bark  # Same color, no attachment to the base.
    old = segment_root_candidate(rgb, trunk, CONFIG, estimated_fallback=EstimatedRootConfig())
    new = segment_root_candidate(
        rgb,
        trunk,
        CONFIG,
        estimated_fallback=EstimatedRootConfig(),
        robust_search=RobustRootSearchConfig(),
    )
    assert not old.result.masks["root_roi"][y + 2, 90]
    assert new.result.masks["root_roi"][y + 2, 90]
    assert new.result.masks["root"][y + 2, 90]
    assert not new.result.masks["root"][y + 32, 655]
    assert not (new.result.masks["root"] & stem).any()
    assert new.state.status == SegmentationStatus.PARTIAL


def test_chroma_affinity_tolerates_lighting_without_accepting_different_chroma():
    from tree_cbir.segmentation.root_search import RobustRootSearchConfig, bark_affinity

    lab = np.array([[[50, 10, 20], [62, 10, 20], [50, 40, -30]]], dtype=np.float32)
    basal = np.array([[True, False, False]])
    selected = bark_affinity(
        lab, basal, 5, RobustRootSearchConfig(luminance_weight=0.25, palette_bins=3)
    )
    np.testing.assert_array_equal(selected, [[True, True, False]])
    assert np.linalg.norm(lab[0, 1] - lab[0, 0]) > 5  # Old full-Lab rule rejects this root.


def test_robust_search_configuration_and_opt_in_are_explicit(synthetic_tree_factory):
    from tree_cbir.segmentation.root_search import RobustRootSearchConfig

    scene = synthetic_tree_factory()
    with pytest.raises(ValueError, match="explicit"):
        segment_root_candidate(
            scene.rgb, scene.trunk, CONFIG, robust_search=RobustRootSearchConfig()
        )
    for kwargs in (
        {"luminance_weight": 0},
        {"palette_bins": 0},
        {"closing_size": 2},
        {"component_height_fraction": float("nan")},
    ):
        with pytest.raises(ValueError):
            RobustRootSearchConfig(**kwargs)
