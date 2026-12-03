"""Independent regional evidence, version pins and extraction failure boundaries."""

from dataclasses import replace

import numpy as np
import pytest

from tree_cbir.component_contracts import ComponentResult
from tree_cbir.config import FEATURE_GROUP_SLICES, FEATURE_IDS, FeatureGroup
from tree_cbir.extractor import extract_features
from tree_cbir.features.context import ContextConfig, measure_context_features
from tree_cbir.models import ExtractionProfile, ExtractionProfileKind, SegmentationStatus
from tree_cbir.segmentation.context import observe_context
from tree_cbir.segmentation.context_component import ContextRegionInput, make_context_registration

CONFIG = ContextConfig("fixture-context-m1", {}, 1, 50, 150, 20)


def test_estimated_ground_changes_boundary_but_never_claims_reliable_roi(synthetic_tree_factory):
    from tree_cbir.extractor import ComponentInputs
    from tree_cbir.segmentation.context_region import EstimatedGroundConfig, estimated_ground_region
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig

    scene = synthetic_tree_factory()
    regions = estimated_ground_region(
        scene.rgb,
        ComponentInputs(trunk=scene.trunk),
        EstimatedGroundConfig(),
        EstimatedRootConfig(),
    )
    assert not regions.roi_reliable and regions.roi_source.startswith("estimated-visible-trunk")
    assert regions.lower_roi.any() and (~regions.lower_roi).any()
    first_row = int(np.nonzero(regions.lower_roi)[0].min())
    assert first_row > 0
    assert np.all(regions.lower_roi[first_row:]) and not regions.lower_roi[:first_row].any()
    callback = make_context_registration(
        CONFIG, lambda rgb, inputs: regions, roi_profile="synthetic-estimated-ground"
    )
    result = callback.operation(scene.rgb, ComponentInputs(trunk=scene.trunk))
    assert not result.valid.any()
    assert not (
        result.segmentation.result.masks["ground"] & scene.trunk.result.masks["trunk"]
    ).any()


def test_missing_trunk_ground_fallback_is_explicit_and_configuration_checked(
    synthetic_tree_factory,
):
    from tree_cbir.extractor import ComponentInputs
    from tree_cbir.segmentation.context_region import EstimatedGroundConfig, estimated_ground_region
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig

    scene = synthetic_tree_factory()
    regions = estimated_ground_region(
        scene.rgb, ComponentInputs(), EstimatedGroundConfig(), EstimatedRootConfig()
    )
    assert not regions.roi_reliable and "fixed" in regions.roi_source
    assert int(regions.lower_roi.sum()) == 256 * 768
    for kwargs in ({"above_base_widths": -1}, {"fallback_start_fraction": 1}):
        with pytest.raises(ValueError):
            EstimatedGroundConfig(**kwargs)


def parts(scene):
    observations = {g: getattr(scene, g.value) for g in FeatureGroup if g != FeatureGroup.CONTEXT}
    observations[FeatureGroup.BRANCH] = replace(
        scene.branch,
        geometry=replace(
            scene.branch.geometry, canopy_roi_used=scene.canopy.result.masks["canopy_roi"]
        ),
    )
    return observations


def independent_context(scene, **kwargs):
    upstream = parts(scene)
    upstream[FeatureGroup.ROOT] = None
    return observe_context(
        scene.context.result.masks["lower_roi"],
        upstream,
        version=scene.context.state.version,
        roi_source="synthetic-lower-roi",
        roi_reliable=True,
        **kwargs,
    )


def test_regional_root_evidence_preserves_only_supported_region(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    obs = independent_context(
        scene,
        independent_exclusions={"background": {FeatureGroup.ROOT: scene.root}},
        independent_exclusion_source="explicit-independent-fixture-observation",
    )
    assert obs.state.status == SegmentationStatus.PARTIAL
    assert obs.result.diagnostics["ground_quality"] == "unreliable"
    assert obs.result.diagnostics["background_quality"] == "measured"
    assert not (obs.result.masks["background"] & scene.tree_mask).any()
    measured = measure_context_features(scene.rgb, obs, CONFIG)
    assert measured.valid.tolist() == [False] * 9 + [True] * 3
    assert measured.diagnostics["independent_exclusions"] == {"ground": [], "background": ["root"]}


def test_independent_evidence_requires_provenance_and_trusted_status(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    evidence = {"background": {FeatureGroup.ROOT: scene.root}}
    with pytest.raises(ValueError, match="provenance"):
        independent_context(scene, independent_exclusions=evidence)
    uncertain = replace(
        scene.root, state=replace(scene.root.state, status=SegmentationStatus.UNCERTAIN)
    )
    with pytest.raises(ValueError, match="trustworthy"):
        independent_context(
            scene,
            independent_exclusions={"background": {FeatureGroup.ROOT: uncertain}},
            independent_exclusion_source="fixture",
        )


def test_context_callback_passes_regional_evidence_through_a_guards(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    upstream = [
        ComponentResult(
            observation,
            FEATURE_IDS[FEATURE_GROUP_SLICES[group]],
            np.zeros(len(FEATURE_IDS[FEATURE_GROUP_SLICES[group]])),
            np.zeros(len(FEATURE_IDS[FEATURE_GROUP_SLICES[group]]), dtype=bool),
        )
        for group, observation in parts(scene).items()
        if group != FeatureGroup.ROOT
    ]
    callback = make_context_registration(
        CONFIG,
        lambda rgb, inputs: ContextRegionInput(
            scene.context.result.masks["lower_roi"],
            "fixture",
            True,
            {"background": {FeatureGroup.ROOT: scene.root}},
            "independent-fixture",
        ),
        roi_profile="fixture-lower-v1",
    )
    pins = {item.segmentation.group: item.segmentation.state.version for item in upstream}
    pins[FeatureGroup.CONTEXT] = callback.version
    profile = ExtractionProfile("c-context-m1", "1", ExtractionProfileKind.FIXTURE, pins)
    result = extract_features(
        scene.rgb, profile=profile, registrations=[callback], component_results=upstream
    )
    assert result.components[FeatureGroup.CONTEXT].status == SegmentationStatus.PARTIAL
    assert not result.valid[26:35].any()
    assert result.valid[35:38].all()
    assert not (result.masks["background"] & scene.tree_mask).any()
    assert result.diagnostics["context"]["features"]["independent_exclusions"]["background"] == [
        "root"
    ]


def test_context_pin_changes_with_roi_policy_and_freezes_color_mapping(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    cfg = replace(CONFIG, colors={})
    selector = lambda rgb, inputs: ContextRegionInput(  # noqa: E731
        scene.context.result.masks["lower_roi"], "fixture", True
    )
    first = make_context_registration(cfg, selector, roi_profile="fixture-v1")
    assert (
        first.version == make_context_registration(cfg, selector, roi_profile="fixture-v1").version
    )
    assert (
        first.version != make_context_registration(cfg, selector, roi_profile="fixture-v2").version
    )
    # A caller mutating the original mapping cannot change the captured callback.
    cfg.colors["green"] = None
    from tree_cbir.extractor import ComponentInputs

    inputs = ComponentInputs(**{group.value: obs for group, obs in parts(scene).items()})
    assert first.operation(scene.rgb, inputs).valid[3:6].all()
