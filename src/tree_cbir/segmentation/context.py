"""Derive disjoint context regions from the available tree observations."""

from collections.abc import Mapping

import numpy as np

from ..component_contracts import ComponentSegmentation, MeasurementQuality, validate_mask
from ..config import FeatureGroup
from ..models import (
    AlgorithmVersion,
    BinaryMask,
    ComponentState,
    SegmentationResult,
    SegmentationStatus,
)


def observe_context(
    lower_roi: BinaryMask,
    components,
    *,
    version: AlgorithmVersion,
    roi_source: str,
    roi_reliable: bool,
    independent_exclusions: Mapping[str, Mapping[FeatureGroup, ComponentSegmentation]]
    | None = None,
    independent_exclusion_source: str = "",
) -> ComponentSegmentation[None]:
    """Use independently verified regional observations only when explicitly supplied.

    These observations must come from a qualified detector/inspected fixture,
    never from evaluation references in a production query. A regional absence
    is an explicit judgment, not an inference from an empty uncertain mask.
    """
    validate_mask(lower_roi)
    if not roi_source.strip():
        raise ValueError("lower ROI requires provenance")
    groups = tuple(g for g in FeatureGroup if g != FeatureGroup.CONTEXT)
    if set(components) - set(groups):
        raise ValueError("unexpected context input")
    excluded = np.zeros_like(lower_roi)
    unresolved = []
    for group in groups:
        obs = components.get(group)
        if obs is not None:
            if obs.group != group:
                raise ValueError("component registered under wrong group")
            mask = obs.result.masks.get(group.value)
            if mask is not None:
                excluded |= mask
            if obs.state.status in (
                SegmentationStatus.RELIABLE,
                SegmentationStatus.CONFIRMED_ABSENT,
            ):
                continue
        unresolved.append(group.value)

    independent = independent_exclusions or {}
    if set(independent) - {"ground", "background"}:
        raise ValueError("unexpected independent context region")
    if independent and not independent_exclusion_source.strip():
        raise ValueError("independent exclusions require provenance")
    masks = {}
    covered = {}
    quality = {}
    for region, domain in (("ground", lower_roi), ("background", ~lower_roi)):
        regional_excluded = excluded.copy()
        covered[region] = []
        for group, observation in independent.get(region, {}).items():
            if group not in groups or observation.group != group:
                raise ValueError("unexpected independent exclusion group")
            if observation.state.status not in (
                SegmentationStatus.RELIABLE,
                SegmentationStatus.CONFIRMED_ABSENT,
            ):
                raise ValueError("independent exclusion must be a trustworthy observation")
            mask = observation.result.masks.get(group.value)
            if mask is None:
                raise ValueError("independent exclusion requires its component mask")
            regional_excluded |= mask
            covered[region].append(group.value)
        masks[region] = domain & ~regional_excluded
        trusted = (
            roi_reliable
            and lower_roi.any()
            and set(unresolved).issubset(covered[region])
            and masks[region].any()
        )
        quality[region] = MeasurementQuality.MEASURED if trusted else MeasurementQuality.UNRELIABLE
    trustworthy = sum(q == MeasurementQuality.MEASURED for q in quality.values())
    status = (
        SegmentationStatus.RELIABLE
        if trustworthy == 2
        else SegmentationStatus.PARTIAL
        if trustworthy
        else SegmentationStatus.UNCERTAIN
    )
    return ComponentSegmentation(
        FeatureGroup.CONTEXT,
        ComponentState(status, version=version),
        SegmentationResult(
            {"lower_roi": lower_roi, **masks},
            {
                "roi_source": roi_source,
                "contamination_risk": trustworthy != 2,
                "unresolved_components": unresolved,
                "ground_quality": quality["ground"].value,
                "background_quality": quality["background"].value,
                "independent_exclusions": covered,
                "independent_exclusion_source": independent_exclusion_source,
            },
        ),
    )
