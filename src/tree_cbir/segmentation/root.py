"""Package observed root pixels and their provenance on the shared image grid."""

import numpy as np

from ..component_contracts import (
    ComponentSegmentation,
    Measurement,
    MeasurementQuality,
    RootGeometry,
    validate_mask,
)
from ..config import FeatureGroup
from ..models import BinaryMask, ComponentState, SegmentationResult, SegmentationStatus
from ..utils.geometry import bounding_box
from ..utils.morphology import skeleton


def observe_roots(
    root_mask: BinaryMask,
    roi: BinaryMask,
    *,
    state: ComponentState,
    roi_quality: MeasurementQuality,
    roi_source: str,
) -> ComponentSegmentation[RootGeometry]:
    """Adapt an upstream observation. Its producer supplies the visibility judgment."""
    validate_mask(root_mask)
    validate_mask(roi)
    if not roi_source.strip() or not roi.any() or np.any(root_mask & ~roi):
        raise ValueError("root observation requires a named, nonempty ROI containing the mask")
    confirmed = state.status == SegmentationStatus.CONFIRMED_ABSENT
    if confirmed and roi_quality != MeasurementQuality.MEASURED:
        raise ValueError("confirmed absence requires a trustworthy inspected ROI")
    box = bounding_box(root_mask)
    quality = (
        MeasurementQuality.MEASURED
        if state.status == SegmentationStatus.RELIABLE
        else MeasurementQuality.UNRELIABLE
    )
    geometry = RootGeometry(
        roi_quality,
        Measurement(box, quality) if box else Measurement(),
        Measurement(skeleton(root_mask), quality) if box else Measurement(),
    )
    return ComponentSegmentation(
        FeatureGroup.ROOT,
        state,
        SegmentationResult({"root": root_mask, "root_roi": roi}, {"roi_source": roi_source}),
        geometry,
    )
