"""P08 orchestration of explicitly supplied, versioned component operations."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

import numpy as np

from .component_contracts import (
    BranchGeometry,
    CanopyGeometry,
    ComponentResult,
    ComponentSegmentation,
    MeasurementQuality,
    RootGeometry,
    TrunkGeometry,
    assemble_feature_groups,
    has_measured_trunk_width,
    run_component,
    validate_image,
)
from .config import FEATURE_GROUP_SLICES, FEATURE_IDS, FeatureGroup
from .models import (
    AlgorithmVersion,
    BinaryMask,
    ComponentState,
    ExtractionProfile,
    ExtractionProfileKind,
    FeatureExtractionResult,
    ImageMetadata,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)

_DEPENDENCIES = MappingProxyType(
    {
        FeatureGroup.TRUNK: (),
        FeatureGroup.CANOPY: (FeatureGroup.TRUNK,),
        FeatureGroup.BRANCH: (FeatureGroup.TRUNK, FeatureGroup.CANOPY),
        FeatureGroup.ROOT: (FeatureGroup.TRUNK,),
        FeatureGroup.CONTEXT: (
            FeatureGroup.TRUNK,
            FeatureGroup.CANOPY,
            FeatureGroup.BRANCH,
            FeatureGroup.ROOT,
        ),
    }
)
_KNOWN_OBSERVATIONS = (SegmentationStatus.RELIABLE, SegmentationStatus.CONFIRMED_ABSENT)
_AREA_OBSERVATIONS = (*_KNOWN_OBSERVATIONS, SegmentationStatus.PARTIAL)
_NO_OBSERVATION = (SegmentationStatus.FAILED, SegmentationStatus.UNAVAILABLE)


@dataclass(frozen=True)
class ComponentInputs:
    """Observations are shared by reference and are read-only by contract."""

    metadata: ImageMetadata | None = None
    trunk: ComponentSegmentation[TrunkGeometry] | None = None
    canopy: ComponentSegmentation[CanopyGeometry] | None = None
    branch: ComponentSegmentation[BranchGeometry] | None = None
    root: ComponentSegmentation[RootGeometry] | None = None

    @property
    def canopy_roi(self) -> BinaryMask | None:
        return None if self.canopy is None else self.canopy.result.masks.get("canopy_roi")

    @property
    def canopy_roi_quality(self) -> MeasurementQuality:
        geometry = self.canopy.geometry if self.canopy is not None else None
        return geometry.roi_quality if geometry is not None else MeasurementQuality.UNAVAILABLE


@dataclass(frozen=True)
class ComponentRegistration:
    group: FeatureGroup
    version: AlgorithmVersion
    kind: ExtractionProfileKind
    operation: Callable[[RGBImage, ComponentInputs], ComponentResult[object]]

    def __post_init__(self) -> None:
        if not isinstance(self.group, FeatureGroup):
            raise ValueError("registration group must be a FeatureGroup")
        if not isinstance(self.version, AlgorithmVersion) or not callable(self.operation):
            raise ValueError("registration requires an algorithm version and callable operation")
        if not isinstance(self.kind, ExtractionProfileKind):
            raise ValueError("registration kind must be an ExtractionProfileKind")


def extract_features(
    rgb: RGBImage,
    *,
    profile: ExtractionProfile,
    registrations: Iterable[ComponentRegistration] = (),
    component_results: Iterable[ComponentResult[object]] = (),
    metadata: ImageMetadata | None = None,
) -> FeatureExtractionResult:
    """Run each supplied component once in dependency order, then assemble X0–X37."""
    validate_image(rgb)
    supplied: dict[FeatureGroup, ComponentResult[object] | ComponentRegistration] = {}
    for producer in (*registrations, *component_results):
        if isinstance(producer, ComponentRegistration):
            group = producer.group
        else:
            if profile.kind != ExtractionProfileKind.FIXTURE:
                raise ValueError("precomputed component results require a fixture profile")
            group = producer.segmentation.group
        if group in supplied:
            raise ValueError(f"duplicate component source for {group}")
        supplied[group] = producer

    results: dict[FeatureGroup, ComponentResult[object]] = {}
    for group, dependencies in _DEPENDENCIES.items():
        producer = supplied.get(group)
        if producer is None:
            continue
        inputs = ComponentInputs(
            metadata=metadata,
            **{dep.value: results[dep].segmentation for dep in dependencies if dep in results},
        )
        results[group] = _run_group(rgb, group, producer, profile, inputs)

    return replace(assemble_feature_groups(results.values()), profile=profile)


def _run_group(
    rgb: RGBImage,
    group: FeatureGroup,
    producer: ComponentResult[object] | ComponentRegistration,
    profile: ExtractionProfile,
    inputs: ComponentInputs,
) -> ComponentResult[object]:
    expected = profile.component_versions.get(group)
    if isinstance(producer, ComponentRegistration):
        if producer.kind != profile.kind:
            return _reject(group, expected or producer.version, "registration_kind_mismatch")
        if expected is None:
            return _reject(group, producer.version, "component_not_pinned_in_profile")
        if producer.version != expected:
            return _reject(group, expected, "registration_version_mismatch", producer.version)
    else:
        version = producer.segmentation.state.version
        if version is None:
            # Preserve explicit unavailability without trusting any mutable payload.
            diagnostics = {
                "reason": "component_reported_unavailable",
                **producer.segmentation.result.diagnostics,
            }
            return _empty_result(group, producer.segmentation.state, diagnostics)
        if expected is None:
            return _reject(group, version, "component_not_pinned_in_profile")

    def operation(image: RGBImage) -> ComponentResult[object]:
        result = (
            producer.operation(image, inputs)
            if isinstance(producer, ComponentRegistration)
            else producer
        )
        if not isinstance(result, ComponentResult):
            return _reject(group, expected, "invalid_component_result")
        observation = result.segmentation
        if observation.group != group:
            return _reject(group, expected, "component_group_mismatch", observation.state.version)
        version = observation.state.version
        if version != expected:
            return _reject(group, expected, "component_version_mismatch", version)
        # Revalidate snapshots as their ndarray payloads can have been mutated after construction.
        if observation.geometry is not None:
            replace(observation.geometry)
        result = replace(result, segmentation=replace(observation))
        return _gate_dependencies(result, inputs)

    return run_component(group, rgb, expected, operation)


def _reject(
    group: FeatureGroup,
    expected: AlgorithmVersion,
    reason: str,
    observed: AlgorithmVersion | None = None,
) -> ComponentResult[object]:
    diagnostics: dict[str, object] = {"reason": reason}
    if observed is not None:
        diagnostics["returned_or_registered_version"] = {
            "algorithm": observed.algorithm,
            "revision": observed.revision,
            "config_version": observed.config_version,
        }
    return _empty_result(
        group, ComponentState(SegmentationStatus.FAILED, version=expected), diagnostics
    )


def _empty_result(
    group: FeatureGroup, state: ComponentState, diagnostics: dict[str, object]
) -> ComponentResult[object]:
    feature_ids = FEATURE_IDS[FEATURE_GROUP_SLICES[group]]
    return ComponentResult(
        ComponentSegmentation(group, state, SegmentationResult({}, diagnostics)),
        feature_ids,
        np.zeros(len(feature_ids), dtype=np.float64),
        np.zeros(len(feature_ids), dtype=bool),
        {"invalid_features": dict.fromkeys(feature_ids, diagnostics["reason"])},
    )


def _gate_dependencies(
    result: ComponentResult[object], inputs: ComponentInputs
) -> ComponentResult[object]:
    observation = result.segmentation
    status = observation.state.status
    if status in _NO_OBSERVATION:
        return result

    reasons: dict[str, str] = {}
    if status == SegmentationStatus.CONFIRMED_ABSENT:
        reasons.update(dict.fromkeys(result.feature_ids[1:], "structure_confirmed_absent"))
        if result.valid[0] and result.values[0] != 0:
            reasons[result.feature_ids[0]] = "inconsistent_absence_value"

    masks = observation.result.masks
    match observation.group:
        case FeatureGroup.TRUNK:
            trunk_mask = masks.get("trunk")
            if status != SegmentationStatus.CONFIRMED_ABSENT and (
                trunk_mask is None or not trunk_mask.any()
            ):
                reasons.update(dict.fromkeys(result.feature_ids, "no_observed_trunk"))
        case FeatureGroup.CANOPY:
            if not _measured_roi(masks.get("canopy_roi"), observation.geometry):
                reasons["X9"] = "canopy_roi_unavailable_or_unreliable"
                if status == SegmentationStatus.CONFIRMED_ABSENT:
                    result = _with_status(result, SegmentationStatus.UNCERTAIN)
            if status not in _AREA_OBSERVATIONS:
                reasons["X9"] = "foliage_visibility_unknown"
            foliage = masks.get("canopy")
            if foliage is None or not foliage.any():
                if status != SegmentationStatus.CONFIRMED_ABSENT:
                    reasons["X9"] = "foliage_visibility_unknown"
                reasons.update(
                    (feature, "no_observed_foliage") for feature in result.feature_ids[1:]
                )
        case FeatureGroup.BRANCH:
            result = _check_branch_roi(result, inputs, reasons)
        case FeatureGroup.ROOT:
            trunk = inputs.trunk.geometry if inputs.trunk is not None else None
            trusted_base = trunk is not None and trunk.base.quality == MeasurementQuality.MEASURED
            if not trusted_base:
                reasons["X24"] = "trunk_base_unavailable_or_unreliable"
            if (
                not trusted_base
                or not has_measured_trunk_width(trunk)
                or not _measured_roi(masks.get("root_roi"), observation.geometry)
            ):
                reasons["X20"] = "root_roi_or_trunk_geometry_unavailable_or_unreliable"
                if status == SegmentationStatus.CONFIRMED_ABSENT:
                    result = _with_status(result, SegmentationStatus.UNCERTAIN)
            elif status not in _AREA_OBSERVATIONS:
                reasons["X20"] = "root_visibility_unknown"
            roots = masks.get("root")
            if status != SegmentationStatus.CONFIRMED_ABSENT and (roots is None or not roots.any()):
                reasons.update(dict.fromkeys(result.feature_ids, "no_observed_roots"))
        case FeatureGroup.CONTEXT:
            reasons.update(_context_reasons(result, inputs))

    if not reasons:
        return result
    valid = result.valid.copy()
    invalid_features = dict(result.diagnostics.get("invalid_features", {}))
    for index, feature in enumerate(result.feature_ids):
        if reason := reasons.get(feature):
            valid[index] = False
            invalid_features.setdefault(feature, reason)
    return replace(
        result,
        valid=valid,
        diagnostics={**result.diagnostics, "invalid_features": invalid_features},
    )


def _measured_roi(mask: BinaryMask | None, geometry: object) -> bool:
    return (
        mask is not None
        and bool(mask.any())
        and isinstance(geometry, (CanopyGeometry, RootGeometry))
        and geometry.roi_quality == MeasurementQuality.MEASURED
    )


def _check_branch_roi(
    result: ComponentResult[object], inputs: ComponentInputs, reasons: dict[str, str]
) -> ComponentResult[object]:
    observation = result.segmentation
    geometry = observation.geometry
    mask = observation.result.masks.get("branch")
    used_roi = geometry.canopy_roi_used if isinstance(geometry, BranchGeometry) else None
    selected_roi = inputs.canopy_roi
    if used_roi is not None and mask is not None and np.any(mask & ~used_roi):
        version = observation.state.version
        assert version is not None
        return _reject(FeatureGroup.BRANCH, version, "branch_mask_outside_declared_roi")

    measured_roi = (
        selected_roi is not None
        and selected_roi.any()
        and inputs.canopy_roi_quality == MeasurementQuality.MEASURED
    )
    measured_topology = (
        isinstance(geometry, BranchGeometry)
        and geometry.skeleton.quality == MeasurementQuality.MEASURED
        and geometry.skeleton.value is not None
        and geometry.skeleton.value.any()
        and mask is not None
        and not np.any(geometry.skeleton.value & ~mask)
    )
    if (
        measured_roi
        and used_roi is not None
        and (used_roi is selected_roi or np.array_equal(used_roi, selected_roi))
    ):
        status = observation.state.status
        if (
            mask is None
            or status not in _AREA_OBSERVATIONS
            or (status != SegmentationStatus.CONFIRMED_ABSENT and not mask.any())
        ):
            reasons["X17"] = "branch_visibility_unknown"
        if not measured_topology:
            reasons.update(dict.fromkeys(("X18", "X19"), "branch_topology_unavailable"))
        return replace(result, diagnostics={**result.diagnostics, "shared_canopy_roi": "matched"})

    reasons["X17"] = (
        "branch_canopy_roi_missing_or_mismatched"
        if measured_roi
        else "canopy_roi_unavailable_or_unreliable"
    )
    result = replace(
        result, diagnostics={**result.diagnostics, "shared_canopy_roi": reasons["X17"]}
    )
    # Independent topology can support X18/X19 without establishing full ROI coverage.
    if measured_topology and isinstance(geometry, BranchGeometry) and geometry.independent_topology:
        return _with_status(result, SegmentationStatus.PARTIAL)
    reasons.update(dict.fromkeys(("X18", "X19"), "independent_branch_topology_unavailable"))
    return _with_status(result, SegmentationStatus.UNCERTAIN)


def _with_status(
    result: ComponentResult[object], status: SegmentationStatus
) -> ComponentResult[object]:
    observation = result.segmentation
    return replace(
        result, segmentation=replace(observation, state=replace(observation.state, status=status))
    )


def _context_reasons(result: ComponentResult[object], inputs: ComponentInputs) -> dict[str, str]:
    exclusions = result.diagnostics.get("independent_exclusions", {})
    unresolved = {
        group
        for group in ("trunk", "canopy", "branch", "root")
        if (observation := getattr(inputs, group)) is None
        or observation.state.status not in _KNOWN_OBSERVATIONS
    }
    masks = result.segmentation.result.masks
    reasons: dict[str, str] = {}
    for region, feature_ids in (
        ("ground", result.feature_ids[:6]),
        ("background", result.feature_ids[6:]),
    ):
        region_mask = masks.get(region)
        covered = exclusions.get(region, ()) if isinstance(exclusions, Mapping) else ()
        covered_groups = (
            {group for group in covered if isinstance(group, str)}
            if isinstance(covered, (tuple, list))
            else set()
        )
        if region_mask is None or not region_mask.any():
            reasons.update(dict.fromkeys(feature_ids, "context_region_unavailable"))
        elif not unresolved.issubset(covered_groups):
            reasons.update(dict.fromkeys(feature_ids, "unresolved_tree_exclusions"))
    return reasons
