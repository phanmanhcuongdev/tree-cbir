"""C's callback compatibility with the published A orchestrator (fixtures only)."""

from dataclasses import replace

import numpy as np
import pytest

from tree_cbir.component_contracts import ComponentResult
from tree_cbir.config import FEATURE_GROUP_SLICES, FEATURE_IDS, FeatureGroup
from tree_cbir.extractor import extract_features
from tree_cbir.features.root import RootMeasurementConfig
from tree_cbir.models import ExtractionProfile, ExtractionProfileKind, SegmentationStatus
from tree_cbir.segmentation.root_candidate import RootCandidateConfig
from tree_cbir.segmentation.root_component import make_root_registration


def registration(**kwargs):
    return make_root_registration(
        RootCandidateConfig(4, 1, 4, 5),
        RootMeasurementConfig(0.25, 1),
        canny_low=50,
        canny_high=kwargs.get("high", 150),
    )


@pytest.mark.parametrize("case", ["complete", "missing", "uncertain_base", "unreliable_width"])
def test_root_callback_uses_upstream_geometry_without_promoting_candidates(
    synthetic_tree_factory, case
):
    scene = synthetic_tree_factory(trunk_case=case)
    callback = registration()
    pins = {FeatureGroup.ROOT: callback.version}
    upstream = []
    if scene.trunk is not None:
        ids = FEATURE_IDS[FEATURE_GROUP_SLICES[FeatureGroup.TRUNK]]
        pins[FeatureGroup.TRUNK] = scene.trunk.state.version
        upstream.append(ComponentResult(scene.trunk, ids, np.zeros(9), np.zeros(9, dtype=bool)))
    profile = ExtractionProfile("c-root-m1", "1", ExtractionProfileKind.FIXTURE, pins)
    result = extract_features(
        scene.rgb, profile=profile, registrations=[callback], component_results=upstream
    )
    assert result.profile.identity == profile.identity
    assert result.components[FeatureGroup.ROOT].version == callback.version
    assert not result.valid[20:26].any()
    assert result.components[FeatureGroup.ROOT].status == (
        SegmentationStatus.PARTIAL if case == "complete" else SegmentationStatus.UNCERTAIN
    )
    if case == "complete":
        assert result.masks["root"].any()


def test_root_pin_covers_configuration_and_rejects_production(synthetic_tree_factory):
    first = registration()
    assert first.version == registration().version
    assert first.version != registration(high=160).version
    profile = ExtractionProfile(
        "unapproved", "1", ExtractionProfileKind.PRODUCTION, {FeatureGroup.ROOT: first.version}
    )
    result = extract_features(synthetic_tree_factory().rgb, profile=profile, registrations=[first])
    assert result.components[FeatureGroup.ROOT].status == SegmentationStatus.FAILED
    assert not result.valid.any()
    assert result.diagnostics["root"]["reason"] == "registration_kind_mismatch"
    with pytest.raises(ValueError, match="Canny"):
        make_root_registration(
            RootCandidateConfig(4, 1, 4, 5),
            RootMeasurementConfig(0.25, 1),
            canny_low=150,
            canny_high=50,
        )


def test_root_callback_accepts_a_hybrid_provider(synthetic_tree_factory):
    from tree_cbir.extractor import ComponentRegistration
    from tree_cbir.segmentation.trunk_component import HYBRID_TRUNK_VERSION, extract_hybrid_trunk

    root = registration()
    trunk = ComponentRegistration(
        FeatureGroup.TRUNK,
        HYBRID_TRUNK_VERSION,
        ExtractionProfileKind.FIXTURE,
        lambda rgb, inputs: extract_hybrid_trunk(rgb),
    )
    profile = ExtractionProfile(
        "hybrid-c-development",
        "1",
        ExtractionProfileKind.FIXTURE,
        {r.group: r.version for r in (trunk, root)},
    )
    result = extract_features(
        synthetic_tree_factory().rgb, profile=profile, registrations=[root, trunk]
    )
    assert result.values.shape == (38,)
    assert result.components[FeatureGroup.ROOT].status != SegmentationStatus.FAILED
    assert not result.valid[20:26].any()
    # Neither provider changed the explicit fixture profile to production.
    assert replace(profile).identity == result.profile.identity


def test_estimated_root_geometry_never_becomes_valid_feature_evidence(synthetic_tree_factory):
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig

    scene = synthetic_tree_factory()
    uncertain = replace(
        scene.trunk, state=replace(scene.trunk.state, status=SegmentationStatus.UNCERTAIN)
    )
    root = make_root_registration(
        RootCandidateConfig(4, 1, 4, 5),
        RootMeasurementConfig(0.25, 1),
        canny_low=50,
        canny_high=150,
        estimated_fallback=EstimatedRootConfig(),
    )
    assert root.version != registration().version and root.version.revision == "3"
    profile = ExtractionProfile(
        "estimated-root-fixture",
        "1",
        ExtractionProfileKind.FIXTURE,
        {FeatureGroup.ROOT: root.version, FeatureGroup.TRUNK: uncertain.state.version},
    )
    upstream = ComponentResult(uncertain, FEATURE_IDS[:9], np.zeros(9), np.zeros(9, dtype=bool))
    result = extract_features(
        scene.rgb, profile=profile, registrations=[root], component_results=[upstream]
    )
    assert result.masks["root"].any()
    assert not result.valid[20:26].any()
    assert result.diagnostics["root"]["estimated_geometry"]["quality"] == "estimated"


def test_robust_search_has_separate_pin_and_keeps_features_invalid(synthetic_tree_factory):
    from tree_cbir.extractor import ComponentInputs
    from tree_cbir.segmentation.root_fallback import EstimatedRootConfig
    from tree_cbir.segmentation.root_search import RobustRootSearchConfig

    scene = synthetic_tree_factory()
    uncertain = replace(
        scene.trunk, state=replace(scene.trunk.state, status=SegmentationStatus.UNCERTAIN)
    )
    kwargs = dict(canny_low=50, canny_high=150, estimated_fallback=EstimatedRootConfig())
    old = make_root_registration(
        RootCandidateConfig(4, 1, 4, 5), RootMeasurementConfig(0.25, 1), **kwargs
    )
    new = make_root_registration(
        RootCandidateConfig(4, 1, 4, 5),
        RootMeasurementConfig(0.25, 1),
        **kwargs,
        robust_search=RobustRootSearchConfig(),
    )
    assert old.version != new.version and new.version.revision == "5"
    result = new.operation(scene.rgb, ComponentInputs(trunk=uncertain))
    assert not result.valid.any() and result.segmentation.result.masks["root"].any()
    assert new.kind == ExtractionProfileKind.FIXTURE
