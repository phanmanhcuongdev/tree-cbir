"""Experimental TC-05 candidate for visible roots attached to an observed trunk base."""

from dataclasses import astuple, dataclass
from hashlib import sha256
from math import ceil, floor, isfinite

import cv2
import numpy as np
from scipy.ndimage import binary_dilation

from ..component_contracts import (
    ComponentSegmentation,
    MeasurementQuality,
    RootGeometry,
    TrunkGeometry,
    validate_image,
)
from ..config import FeatureGroup
from ..models import (
    AlgorithmVersion,
    ComponentState,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)
from .root import observe_roots


@dataclass(frozen=True)
class RootCandidateConfig:
    """ROI extents in trunk widths and maximum CIELAB distance from the basal bark."""

    horizontal_widths: float
    above_widths: float
    below_widths: float
    max_lab_distance: float

    def __post_init__(self):
        if not all(isfinite(v) and v > 0 for v in astuple(self)):
            raise ValueError("root search parameters must be positive and finite")


def segment_root_candidate(
    rgb: RGBImage, trunk: ComponentSegmentation[TrunkGeometry] | None, config: RootCandidateConfig
) -> ComponentSegmentation[RootGeometry]:
    """Use only basal bark appearance and connected pixels on the shared RGB grid."""
    validate_image(rgb)
    if trunk is not None and trunk.group != FeatureGroup.TRUNK:
        raise ValueError("expected a trunk observation")
    digest = sha256(repr(astuple(config)).encode("ascii")).hexdigest()[:16]
    version = AlgorithmVersion("experimental-basal-bark", "1", digest)

    def uncertain(reason):
        diagnostics = {"reason": reason}
        if trunk is not None:
            diagnostics["upstream_trunk_status"] = trunk.state.status.value
        return ComponentSegmentation(
            FeatureGroup.ROOT,
            ComponentState(SegmentationStatus.UNCERTAIN, version=version),
            SegmentationResult({}, diagnostics),
        )

    if trunk is None:
        return uncertain("missing_trunk")
    if trunk.state.status not in (
        SegmentationStatus.RELIABLE,
        SegmentationStatus.PARTIAL,
    ):
        return uncertain("unreliable_trunk")
    geom = trunk.geometry
    measured = MeasurementQuality.MEASURED
    if (
        not geom
        or geom.base.quality != measured
        or geom.width.quality != measured
        or not geom.width.value
    ):
        return uncertain("untrusted_base_or_width")
    stem = trunk.result.masks.get("trunk")
    if stem is None:
        return uncertain("missing_trunk_mask")
    x, y = geom.base.value
    w = geom.width.value
    height, width = stem.shape
    rows = slice(
        max(0, floor(y - config.above_widths * w)),
        min(height, ceil(y + config.below_widths * w) + 1),
    )
    cols = slice(
        max(0, floor(x - config.horizontal_widths * w)),
        min(width, ceil(x + config.horizontal_widths * w) + 1),
    )
    yy, xx = np.ogrid[rows, cols]
    basal = stem[rows, cols] & ((xx - x) ** 2 + (yy - y) ** 2 <= w**2)
    if not basal.any():
        return uncertain("no_bark_at_measured_base")
    lab = cv2.cvtColor(rgb[rows, cols].astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    distance = np.linalg.norm(lab - np.median(lab[basal], axis=0), axis=2)
    candidates = (distance <= config.max_lab_distance) & ~stem[rows, cols]
    _, labels = cv2.connectedComponents(candidates.astype(np.uint8), connectivity=8)
    adjacent = binary_dilation(basal, structure=np.ones((3, 3), dtype=bool))
    attached = np.unique(labels[candidates & adjacent])
    roi = np.zeros_like(stem)
    roi[rows, cols] = True
    mask = np.zeros_like(stem)
    mask[rows, cols] = np.isin(labels, attached)
    # Color consistency alone cannot establish a reliable detection or confirmed absence.
    status = SegmentationStatus.PARTIAL if attached.size else SegmentationStatus.UNCERTAIN
    return observe_roots(
        mask,
        roi,
        state=ComponentState(status, version=version),
        roi_quality=MeasurementQuality.ESTIMATED,
        roi_source="experimental_trunk_base",
    )
