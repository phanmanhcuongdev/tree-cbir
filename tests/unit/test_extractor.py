"""Synthetic P08 orchestration and producer handoff checks."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from tree_cbir.component_contracts import ComponentResult, Measurement, MeasurementQuality
from tree_cbir.config import FEATURE_GROUP_SLICES, FEATURE_IDS
from tree_cbir.config import FeatureGroup as Group
from tree_cbir.extractor import ComponentRegistration, extract_features
from tree_cbir.models import (
    AlgorithmVersion,
    ComponentState,
    ExtractionProfile,
    ExtractionProfileKind,
    ImageMetadata,
    SegmentationResult,
    SegmentationStatus,
)

FIXTURE = ExtractionProfileKind.FIXTURE
PRODUCTION = ExtractionProfileKind.PRODUCTION
RELIABLE = SegmentationStatus.RELIABLE
UNCERTAIN = SegmentationStatus.UNCERTAIN
ABSENT = SegmentationStatus.CONFIRMED_ABSENT
UNAVAILABLE = SegmentationStatus.UNAVAILABLE
FAILED = SegmentationStatus.FAILED
PARTIAL = SegmentationStatus.PARTIAL
OTHER_VERSION = AlgorithmVersion("different-component", "1", "different-config")


def fixture_results(scene):
    results = {}
    for group, feature_slice in FEATURE_GROUP_SLICES.items():
        observation = getattr(scene, group.value)
        if observation is None:
            continue
        if group == Group.BRANCH:
            observation = replace(
                observation,
                geometry=replace(
                    observation.geometry, canopy_roi_used=scene.canopy.result.masks["canopy_roi"]
                ),
            )
        results[group] = ComponentResult(
            observation,
            FEATURE_IDS[feature_slice],
            np.arange(feature_slice.start, feature_slice.stop, dtype=np.float64),
            np.ones(feature_slice.stop - feature_slice.start, dtype=bool),
            {"fixture": group.value},
        )
    return results


def fixture_profile(results, *, kind=FIXTURE):
    return ExtractionProfile(
        "p08-synthetic",
        "ta04-1",
        kind,
        {group: result.segmentation.state.version for group, result in results.items()},
    )


def fixture_extract(scene, outputs, *, profile=None, registrations=(), metadata=None):
    return extract_features(
        scene.rgb,
        profile=profile or fixture_profile(outputs),
        component_results=outputs.values(),
        registrations=registrations,
        metadata=metadata,
    )


def bind(group, outputs, operation, *, kind=FIXTURE, version=None):
    expected = version or outputs[group].segmentation.state.version
    return ComponentRegistration(group, expected, kind, operation)


def test_all_groups_run_once_in_dependency_order_and_share_provenance(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    metadata = ImageMetadata("synthetic", Path("fixture"))
    calls = []
    seen = {}

    def operation_for(group):
        def operation(rgb, inputs):
            calls.append(group)
            seen[group] = (rgb, inputs)
            observation = outputs[group].segmentation
            if group == Group.CANOPY:
                observation = replace(
                    observation,
                    result=replace(observation.result, diagnostics={"roi_source": "fixture_rgb"}),
                )
            return replace(outputs[group], segmentation=observation)

        return operation

    registrations = [bind(group, outputs, operation_for(group)) for group in reversed(list(Group))]
    result = extract_features(
        scene.rgb, profile=profile, registrations=registrations, metadata=metadata
    )

    assert calls == list(Group)
    for rgb, inputs in seen.values():
        assert rgb is scene.rgb and inputs.metadata is metadata
    trunk_inputs = seen[Group.TRUNK][1]
    assert all(getattr(trunk_inputs, group.value) is None for group in list(Group)[:4])
    assert seen[Group.CANOPY][1].trunk.geometry is scene.trunk.geometry
    branch_inputs = seen[Group.BRANCH][1]
    assert branch_inputs.canopy_roi is scene.canopy.result.masks["canopy_roi"]
    assert branch_inputs.canopy_roi_quality == MeasurementQuality.MEASURED
    assert branch_inputs.canopy.result.diagnostics["roi_source"] == "fixture_rgb"
    assert branch_inputs.trunk.result.masks["trunk"] is scene.trunk.result.masks["trunk"]
    assert seen[Group.ROOT][1].trunk.geometry.base.quality == MeasurementQuality.MEASURED
    assert seen[Group.ROOT][1].canopy is None
    context_inputs = seen[Group.CONTEXT][1]
    assert all(getattr(context_inputs, group.value) is not None for group in list(Group)[:4])
    assert context_inputs.branch.geometry.canopy_roi_used is branch_inputs.canopy_roi
    assert context_inputs.root.result.masks["root"] is scene.root.result.masks["root"]

    np.testing.assert_array_equal(result.values, np.arange(38, dtype=np.float64))
    assert result.values.dtype == np.float64 and result.valid.dtype == bool
    assert result.valid.all()
    assert result.profile is profile and result.profile.identity.startswith("fixture:")
    assert result.diagnostics[Group.CANOPY]["roi_source"] == "fixture_rgb"
    assert result.diagnostics[Group.ROOT]["features"]["fixture"] == "root"


def test_out_of_order_precomputed_results_match_canonical_vector(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    reverse = dict(reversed(outputs.items()))
    result = fixture_extract(scene, reverse)
    np.testing.assert_array_equal(result.values, np.arange(38))
    assert result.valid.all()


def test_input_image_contract_is_checked_before_any_component_activity(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    reg = bind(
        Group.TRUNK, outputs, lambda *_: pytest.fail("invalid image was passed to a component")
    )
    with pytest.raises(ValueError, match="canonical RGB"):
        extract_features(scene.rgb[:, :, 0], profile=fixture_profile(outputs), registrations=(reg,))


def test_omitted_groups_keep_finite_placeholders_and_profile_identity(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    kept = {Group.TRUNK: outputs[Group.TRUNK], Group.ROOT: outputs[Group.ROOT]}
    result = fixture_extract(scene, kept, profile=profile)
    assert result.valid[:9].all() and result.valid[20:26].all()
    assert not result.valid[9:20].any() and not result.valid[26:].any()
    for group in (Group.CANOPY, Group.BRANCH, Group.CONTEXT):
        assert result.components[group].status == UNAVAILABLE
        assert result.components[group].version is None
        assert result.diagnostics[group]["reason"] == "component_not_supplied"
    assert result.profile.identity == profile.identity
    empty = extract_features(scene.rgb, profile=profile)
    assert not empty.valid.any() and np.all(empty.values == 0)
    assert empty.profile.identity == profile.identity


def test_duplicate_sources_are_rejected_before_running_anything(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    reg = bind(
        Group.TRUNK, outputs, lambda *_: pytest.fail("duplicate sources triggered execution")
    )
    with pytest.raises(ValueError, match="duplicate component source"):
        fixture_extract(scene, outputs, registrations=(reg,))


@pytest.mark.parametrize(
    "fault", ["exception", "shape", "ids", "nan", "inf", "mask_grid", "containment", "return_type"]
)
def test_contract_errors_isolate_canopy_and_preserve_independent_groups(
    synthetic_tree_factory, fault
):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    canopy = outputs.pop(Group.CANOPY)
    branch = outputs[Group.BRANCH]
    outputs[Group.BRANCH] = replace(
        branch,
        segmentation=replace(
            branch.segmentation,
            geometry=replace(branch.segmentation.geometry, independent_topology=True),
        ),
    )

    def broken(_rgb, _inputs):
        match fault:
            case "exception":
                raise RuntimeError("sensitive component details")
            case "shape":
                return replace(canopy, values=np.ones(7))
            case "ids":
                return replace(canopy, feature_ids=canopy.feature_ids[::-1])
            case "nan" | "inf":
                values = canopy.values.copy()
                values[1] = np.nan if fault == "nan" else np.inf
                return replace(canopy, values=values)
            case "mask_grid" | "containment":
                masks = dict(canopy.segmentation.result.masks)
                if fault == "mask_grid":
                    masks["canopy"] = masks["canopy"][:-1]
                else:
                    masks["canopy"] = masks["canopy"].copy()
                    masks["canopy"][0, 0] = True
                return replace(
                    canopy,
                    segmentation=replace(canopy.segmentation, result=SegmentationResult(masks)),
                )
            case "return_type":
                return None

    reg = ComponentRegistration(Group.CANOPY, canopy.segmentation.state.version, FIXTURE, broken)
    result = fixture_extract(scene, outputs, profile=profile, registrations=(reg,))
    assert result.components[Group.CANOPY].status == FAILED
    assert result.components[Group.CANOPY].version == profile.component_versions[Group.CANOPY]
    assert result.diagnostics[Group.CANOPY]["reason"] == {
        "exception": "RuntimeError",
        "return_type": "invalid_component_result",
    }.get(fault, "ValueError")
    assert "canopy" not in result.masks
    assert not result.valid[9:18].any()
    assert result.valid[:9].all() and result.valid[18:26].all()
    assert not result.valid[26:].any()
    assert "canopy" in result.diagnostics[Group.CONTEXT]["unresolved_components"]
    assert np.isfinite(result.values).all()


def test_nonfinite_invalid_placeholders_are_sanitized_and_mutated_valid_values_rejected(
    synthetic_tree_factory,
):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    trunk = outputs[Group.TRUNK]
    values = trunk.values.copy()
    valid = trunk.valid.copy()
    values[:2] = [np.nan, np.inf]
    valid[:2] = False
    outputs[Group.TRUNK] = replace(trunk, values=values, valid=valid)
    result = fixture_extract(scene, outputs)
    assert result.valid[2:].all()
    assert not result.valid[:2].any()
    np.testing.assert_array_equal(result.values[:2], [0, 0])

    values[2] = np.nan
    result = fixture_extract(scene, outputs)
    assert result.components[Group.TRUNK].status == FAILED
    assert result.diagnostics[Group.TRUNK]["reason"] == "ValueError"
    assert result.valid[9:20].all()


@pytest.mark.parametrize("source", ["registration", "output", "precomputed"])
def test_component_version_mismatch_is_isolated(synthetic_tree_factory, source):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    canopy = outputs.pop(Group.CANOPY)
    wrong_version = replace(
        canopy,
        segmentation=replace(
            canopy.segmentation,
            state=replace(canopy.segmentation.state, version=OTHER_VERSION),
        ),
    )
    registrations = ()
    if source == "registration":
        registrations = (
            ComponentRegistration(
                Group.CANOPY, OTHER_VERSION, FIXTURE, lambda *_: pytest.fail("wrong pin executed")
            ),
        )
    elif source == "output":
        registrations = (
            ComponentRegistration(
                Group.CANOPY, canopy.segmentation.state.version, FIXTURE, lambda *_: wrong_version
            ),
        )
    else:
        outputs[Group.CANOPY] = wrong_version
    result = fixture_extract(scene, outputs, profile=profile, registrations=registrations)
    assert result.components[Group.CANOPY].status == FAILED
    assert result.valid[:9].all() and result.valid[20:26].all()
    assert result.diagnostics[Group.CANOPY]["reason"] == (
        "registration_version_mismatch"
        if source == "registration"
        else "component_version_mismatch"
    )
    assert (
        result.diagnostics[Group.CANOPY]["returned_or_registered_version"]["algorithm"]
        == OTHER_VERSION.algorithm
    )


def test_registration_returning_wrong_group_does_not_replace_correct_group(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    canopy = outputs.pop(Group.CANOPY)
    reg = ComponentRegistration(
        Group.CANOPY, canopy.segmentation.state.version, FIXTURE, lambda *_: outputs[Group.ROOT]
    )
    result = fixture_extract(scene, outputs, profile=profile, registrations=(reg,))
    assert result.components[Group.CANOPY].status == FAILED
    assert result.diagnostics[Group.CANOPY]["reason"] == "component_group_mismatch"
    assert result.components[Group.ROOT].status == RELIABLE and result.valid[20:26].all()


def test_fixture_registration_and_precomputed_results_cannot_enter_production_mode(
    synthetic_tree_factory,
):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    production = fixture_profile(outputs, kind=PRODUCTION)
    fixture = fixture_profile(outputs)
    assert production.identity.startswith("production:") and fixture.identity != production.identity
    reg = bind(Group.TRUNK, outputs, lambda *_: pytest.fail("fixture executed in production mode"))
    result = extract_features(scene.rgb, profile=production, registrations=(reg,))
    assert result.profile is production
    assert not result.valid.any()
    assert result.diagnostics[Group.TRUNK]["reason"] == "registration_kind_mismatch"
    with pytest.raises(ValueError, match="require a fixture profile"):
        fixture_extract(scene, outputs, profile=production)


def test_profile_identity_orders_pins_and_copies_mapping(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    source = dict(reversed(profile.component_versions.items()))
    equivalent = replace(profile, component_versions=source)
    original = equivalent.identity
    source[Group.TRUNK] = OTHER_VERSION
    assert original == profile.identity == equivalent.identity
    assert replace(profile, component_versions=source).identity != original
    assert replace(profile, revision="ta04-2").identity != original


@pytest.mark.parametrize(
    "trunk_case", ["missing", "uncertain_base", "unreliable_width", "zero_width"]
)
def test_trunk_dependency_drives_root_validity_but_does_not_block_canopy(
    synthetic_tree_factory,
    trunk_case,
):
    scene = synthetic_tree_factory(
        trunk_case="complete" if trunk_case == "zero_width" else trunk_case
    )
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    canopy = outputs.pop(Group.CANOPY)
    root = outputs.pop(Group.ROOT)
    if trunk_case == "zero_width":
        trunk = outputs[Group.TRUNK]
        geometry = replace(
            trunk.segmentation.geometry, width=Measurement(0.0, MeasurementQuality.MEASURED)
        )
        outputs[Group.TRUNK] = replace(
            trunk, segmentation=replace(trunk.segmentation, geometry=geometry)
        )

    def canopy_operation(_rgb, inputs):
        if trunk_case == "missing":
            assert inputs.trunk is None
        return replace(
            canopy,
            segmentation=replace(
                canopy.segmentation,
                result=replace(
                    canopy.segmentation.result, diagnostics={"roi_source": "standalone_fixture"}
                ),
            ),
        )

    def root_operation(_rgb, inputs):
        if trunk_case == "missing":
            assert inputs.trunk is None
        elif trunk_case == "uncertain_base":
            assert inputs.trunk.geometry.base.quality == MeasurementQuality.UNRELIABLE
        elif trunk_case == "unreliable_width":
            assert inputs.trunk.geometry.width.quality == MeasurementQuality.UNRELIABLE
        else:
            assert inputs.trunk.geometry.width.value == 0
        # Independently observed topology/edges do not require a reliable trunk base.
        return root

    regs = (
        ComponentRegistration(
            Group.CANOPY, canopy.segmentation.state.version, FIXTURE, canopy_operation
        ),
        ComponentRegistration(Group.ROOT, root.segmentation.state.version, FIXTURE, root_operation),
    )
    result = fixture_extract(scene, outputs, profile=profile, registrations=regs)
    assert result.valid[9:20].all()
    assert result.diagnostics[Group.CANOPY]["roi_source"] == "standalone_fixture"
    assert not result.valid[20]
    assert result.valid[21] and result.valid[23] and result.valid[25]
    assert bool(result.valid[22]) is (trunk_case == "uncertain_base")
    assert bool(result.valid[24]) is (trunk_case not in ("missing", "uncertain_base"))
    if not result.valid[22]:
        assert result.values[22] == 0
        assert (
            result.diagnostics[Group.ROOT]["x22_reason"] == "trunk_width_unavailable_or_unreliable"
        )


@pytest.mark.parametrize("foliage_case", ["leafless", "unknown"])
def test_confirmed_leafless_and_unknown_empty_masks_are_distinct(
    synthetic_tree_factory, foliage_case
):
    scene = synthetic_tree_factory(foliage_case=foliage_case)
    outputs = fixture_results(scene)
    values = outputs[Group.CANOPY].values.copy()
    values[0] = 0
    outputs[Group.CANOPY] = replace(outputs[Group.CANOPY], values=values)
    result = fixture_extract(scene, outputs)
    assert result.values[9] == 0 and bool(result.valid[9]) is (foliage_case == "leafless")
    assert not result.valid[10:17].any() and not result.masks["canopy"].any()
    assert result.valid[17:20].all()
    assert result.components[Group.CANOPY].status == (
        ABSENT if foliage_case == "leafless" else UNCERTAIN
    )
    assert bool(result.valid[26:].all()) is (foliage_case == "leafless")


@pytest.mark.parametrize("independent", [False, True])
def test_mismatched_branch_roi_keeps_only_corroborated_topology(
    synthetic_tree_factory, independent
):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    branch = outputs[Group.BRANCH]
    other_roi = scene.canopy.result.masks["canopy_roi"].copy()
    other_roi[0, 0] = True
    outputs[Group.BRANCH] = replace(
        branch,
        segmentation=replace(
            branch.segmentation,
            geometry=replace(
                branch.segmentation.geometry,
                canopy_roi_used=other_roi,
                independent_topology=independent,
            ),
        ),
    )
    result = fixture_extract(scene, outputs)
    assert result.valid[9:17].all() and not result.valid[17]
    assert result.valid[18:20].tolist() == [independent, independent]
    assert result.components[Group.BRANCH].status == (PARTIAL if independent else UNCERTAIN)
    assert (
        result.diagnostics[Group.BRANCH]["features"]["invalid_features"]["X17"]
        == "branch_canopy_roi_missing_or_mismatched"
    )
    assert not result.valid[26:].any()


def test_branch_containment_failure_does_not_remove_canopy(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    branch = outputs[Group.BRANCH]
    mask = branch.segmentation.result.masks["branch"].copy()
    mask[0, 0] = True
    outputs[Group.BRANCH] = replace(
        branch,
        segmentation=replace(branch.segmentation, result=SegmentationResult({"branch": mask})),
    )
    result = fixture_extract(scene, outputs)
    assert result.valid[9:17].all() and not result.valid[17:20].any()
    assert result.components[Group.BRANCH].status == FAILED
    assert result.diagnostics[Group.BRANCH]["reason"] == "branch_mask_outside_declared_roi"
    assert "branch" not in result.masks


def test_context_gates_each_region_until_every_missing_exclusion_is_corroborated(
    synthetic_tree_factory,
):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    del outputs[Group.TRUNK]
    del outputs[Group.ROOT]
    context = outputs[Group.CONTEXT]
    outputs[Group.CONTEXT] = replace(
        context,
        diagnostics={
            "independent_exclusions": {"ground": ("trunk", "root"), "background": ("trunk",)}
        },
    )
    result = fixture_extract(scene, outputs)
    assert result.valid[26:32].all() and not result.valid[32:38].any()
    diagnostics = result.diagnostics[Group.CONTEXT]
    assert diagnostics["contamination_risk"] is True
    assert diagnostics["unresolved_components"] == ("trunk", "root")
    assert diagnostics["features"]["invalid_features"]["X32"] == "unresolved_tree_exclusions"


def test_context_missing_region_mask_only_gates_its_own_features(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    context = outputs[Group.CONTEXT]
    background = context.segmentation.result.masks["background"]
    outputs[Group.CONTEXT] = replace(
        context,
        segmentation=replace(
            context.segmentation,
            result=SegmentationResult({"background": background}),
        ),
    )
    result = fixture_extract(scene, outputs)
    assert not result.valid[26:32].any() and result.valid[32:].all()
    assert (
        result.diagnostics[Group.CONTEXT]["features"]["invalid_features"]["X26"]
        == "context_region_unavailable"
    )


def test_context_overlapping_root_is_rejected_without_losing_tree_groups(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    context = outputs[Group.CONTEXT]
    masks = dict(context.segmentation.result.masks)
    masks["background"] = masks["background"] | scene.root.result.masks["root"]
    outputs[Group.CONTEXT] = replace(
        context,
        segmentation=replace(context.segmentation, result=SegmentationResult(masks)),
    )
    result = fixture_extract(scene, outputs)
    assert result.valid[:26].all() and not result.valid[26:].any()
    assert result.components[Group.CONTEXT].status == FAILED
    assert result.diagnostics[Group.CONTEXT]["reason"] == "context_overlaps_component_mask"
    assert "root" in result.masks and {"ground", "background", "lower_roi"}.isdisjoint(result.masks)


def test_explicit_unavailable_snapshot_is_passed_as_status_not_missing(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    trunk = outputs[Group.TRUNK]
    absent_observation = replace(
        trunk.segmentation,
        state=ComponentState(UNAVAILABLE),
        result=SegmentationResult({}),
        geometry=None,
    )
    outputs[Group.TRUNK] = replace(
        trunk, segmentation=absent_observation, valid=np.zeros(9, dtype=bool)
    )
    canopy = outputs.pop(Group.CANOPY)

    def operation(_rgb, inputs):
        assert inputs.trunk is not None and inputs.trunk.state.status == UNAVAILABLE
        return canopy

    regs = (
        ComponentRegistration(Group.CANOPY, canopy.segmentation.state.version, FIXTURE, operation),
    )
    result = fixture_extract(scene, outputs, profile=profile, registrations=regs)
    assert result.components[Group.TRUNK].status == UNAVAILABLE
    assert result.valid[9:20].all()


@pytest.mark.parametrize("group", [Group.TRUNK, Group.BRANCH, Group.ROOT])
def test_unknown_empty_masks_do_not_create_valid_features(synthetic_tree_factory, group):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    component = outputs[group]
    observation = component.segmentation
    masks = dict(observation.result.masks)
    masks[group.value] = np.zeros_like(masks[group.value])
    outputs[group] = replace(
        component,
        values=np.zeros_like(component.values),
        segmentation=replace(
            observation,
            state=replace(observation.state, status=PARTIAL),
            result=SegmentationResult(masks),
        ),
    )
    result = fixture_extract(scene, outputs)
    assert not result.valid[FEATURE_GROUP_SLICES[group]].any()
    assert result.components[group].status != ABSENT


def test_mutated_unavailable_snapshot_cannot_create_valid_features(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    profile = fixture_profile(outputs)
    trunk = outputs[Group.TRUNK]
    absent = replace(
        trunk.segmentation,
        state=ComponentState(UNAVAILABLE),
        result=SegmentationResult({}),
        geometry=None,
    )
    valid = np.zeros(9, dtype=bool)
    outputs[Group.TRUNK] = replace(trunk, segmentation=absent, valid=valid)
    valid[:] = True
    result = fixture_extract(scene, outputs, profile=profile)
    assert not result.valid[:9].any()
    assert result.valid[9:20].all()
    assert result.components[Group.TRUNK].status == UNAVAILABLE


def test_mutated_declared_branch_roi_grid_is_rejected(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    outputs = fixture_results(scene)
    branch = outputs[Group.BRANCH]
    roi = branch.segmentation.geometry.canopy_roi_used.copy()
    geometry = replace(branch.segmentation.geometry, canopy_roi_used=roi)
    outputs[Group.BRANCH] = replace(
        branch, segmentation=replace(branch.segmentation, geometry=geometry)
    )
    roi.resize((768, 1024), refcheck=False)
    result = fixture_extract(scene, outputs)
    assert result.components[Group.BRANCH].status == FAILED
    assert result.valid[:17].all()
    assert not result.valid[17:20].any()
