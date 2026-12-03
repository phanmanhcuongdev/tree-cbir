"""Experimental TC-05 candidate for visible roots attached to an observed trunk base."""

from dataclasses import asdict, astuple, dataclass, replace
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
from .root_fallback import EstimatedRootConfig, estimate_visible_base
from .root_search import RobustRootSearchConfig, bark_affinity, close_candidate_gaps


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
    rgb: RGBImage,
    trunk: ComponentSegmentation[TrunkGeometry] | None,
    config: RootCandidateConfig,
    *,
    estimated_fallback: EstimatedRootConfig | None = None,
    robust_search: RobustRootSearchConfig | None = None,
) -> ComponentSegmentation[RootGeometry]:
    """Use only basal bark appearance and connected pixels on the shared RGB grid."""
    validate_image(rgb)
    if robust_search is not None and estimated_fallback is None:
        raise ValueError(
            "robust estimated search requires explicit estimated-fallback configuration"
        )
    if trunk is not None and trunk.group != FeatureGroup.TRUNK:
        raise ValueError("expected a trunk observation")
    settings = repr(astuple(config))
    if estimated_fallback is not None:
        settings += repr(asdict(estimated_fallback))
    if robust_search is not None:
        settings += repr(asdict(robust_search))
    digest = sha256(settings.encode("ascii")).hexdigest()[:16]
    version = AlgorithmVersion(
        "experimental-basal-bark",
        "4" if robust_search else "2" if estimated_fallback else "1",
        digest,
    )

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
    status_supported = trunk.state.status in (
        SegmentationStatus.RELIABLE,
        SegmentationStatus.PARTIAL,
    )
    if not status_supported and estimated_fallback is None:
        return uncertain("unreliable_trunk")
    geom = trunk.geometry
    measured = MeasurementQuality.MEASURED
    trusted_geometry = bool(
        status_supported
        and geom
        and geom.base.quality == measured
        and geom.width.quality == measured
        and geom.width.value
    )
    if not trusted_geometry and estimated_fallback is None:
        return uncertain("untrusted_base_or_width")
    stem = trunk.result.masks.get("trunk")
    if stem is None:
        return uncertain("missing_trunk_mask")
    estimated = None
    if trusted_geometry:
        x, y = geom.base.value
        w = geom.width.value
    else:
        estimated = estimate_visible_base(stem, estimated_fallback)
        if estimated is None:
            return uncertain("insufficient_visible_trunk_support")
        (x, y), w = estimated["base"], estimated["width"]
    height, width = stem.shape
    uncertainty_band = (
        estimated["visible_component_bbox"][3] * robust_search.component_height_fraction
        if robust_search is not None and estimated is not None
        else 0
    )
    rows = slice(
        max(0, floor(y - max(config.above_widths * w, uncertainty_band))),
        min(height, ceil(y + max(config.below_widths * w, uncertainty_band)) + 1),
    )
    cols = slice(
        max(0, floor(x - config.horizontal_widths * w)),
        min(width, ceil(x + config.horizontal_widths * w) + 1),
    )
    if uncertainty_band:
        cols = slice(0, width)
    yy, xx = np.ogrid[rows, cols]
    radius = w * (robust_search.basal_radius_widths if robust_search is not None else 1)
    basal = stem[rows, cols] & ((xx - x) ** 2 + (yy - y) ** 2 <= radius**2)
    if not basal.any():
        return uncertain("no_bark_at_estimated_base" if estimated else "no_bark_at_measured_base")
    lab = cv2.cvtColor(rgb[rows, cols].astype(np.float32) / 255, cv2.COLOR_RGB2LAB)
    if robust_search is None:
        distance = np.linalg.norm(lab - np.median(lab[basal], axis=0), axis=2)
        candidates = (distance <= config.max_lab_distance) & ~stem[rows, cols]
    else:
        candidates = bark_affinity(lab, basal, config.max_lab_distance, robust_search)
        candidates = close_candidate_gaps(
            candidates & ~stem[rows, cols], stem[rows, cols], robust_search
        )
    _, labels = cv2.connectedComponents(candidates.astype(np.uint8), connectivity=8)
    gap = robust_search.connection_gap_px if robust_search is not None else 1
    adjacent = binary_dilation(basal, structure=np.ones((2 * gap + 1, 2 * gap + 1), dtype=bool))
    attached = np.unique(labels[candidates & adjacent])
    roi = np.zeros_like(stem)
    roi[rows, cols] = True
    mask = np.zeros_like(stem)
    mask[rows, cols] = np.isin(labels, attached)
    # Color consistency alone cannot establish a reliable detection or confirmed absence.
    status = SegmentationStatus.PARTIAL if attached.size else SegmentationStatus.UNCERTAIN
    observation = observe_roots(
        mask,
        roi,
        state=ComponentState(status, version=version),
        roi_quality=MeasurementQuality.ESTIMATED,
        roi_source="estimated_visible_trunk_component" if estimated else "experimental_trunk_base",
    )
    if estimated is not None:
        observation = replace(
            observation,
            result=SegmentationResult(
                dict(observation.result.masks),
                {
                    **observation.result.diagnostics,
                    "estimated_geometry": estimated,
                    "upstream_trunk_status": trunk.state.status.value,
                    "reason": "estimated_geometry_candidate_only",
                    "robust_search": asdict(robust_search) if robust_search is not None else None,
                },
            ),
        )
    return observation
