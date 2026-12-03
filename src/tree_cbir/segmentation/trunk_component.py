"""TA-03 bridge from the frozen Hybrid backend to the shared trunk contract."""

from math import isfinite
from numbers import Integral, Real

import cv2
import numpy as np
import skimage

from tree_cbir.component_contracts import (
    ComponentResult,
    ComponentSegmentation,
    Measurement,
    MeasurementQuality,
    Point,
    TrunkGeometry,
    run_component,
    validate_image,
    validate_mask,
)
from tree_cbir.config import FEATURE_IDS, TRUNK, FeatureGroup
from tree_cbir.features.trunk import TrunkFeatureEvidence, measure_trunk_features
from tree_cbir.models import (
    AlgorithmVersion,
    BinaryMask,
    ComponentState,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)
from tree_cbir.utils.geometry import horizontal_bounds

from .trunk import TrunkSegmentation, segment_trunk

HYBRID_TRUNK_VERSION = AlgorithmVersion(
    "trunk-hybrid-auto",
    "iteration-03",
    "ta03-canonical-geometry-v1-a01-a02-pending"
    f"+opencv-{cv2.__version__}+numpy-{np.__version__}+skimage-{skimage.__version__}",
)

_MEASURED = MeasurementQuality.MEASURED
_UNRELIABLE = MeasurementQuality.UNRELIABLE


def segment_hybrid_trunk(rgb: RGBImage) -> ComponentSegmentation[TrunkGeometry]:
    """Get a typed Hybrid observation on the canonical image grid.

    Candidate masks and geometry keep their uncertainty. Backend exceptions
    propagate here and are isolated by the combined component entry point.
    """
    validate_image(rgb)
    return _adapt_hybrid_observation(segment_trunk(rgb, method="hybrid"))


def extract_hybrid_trunk(rgb: RGBImage) -> ComponentResult[TrunkGeometry]:
    """Run Hybrid and measure its observed trunk under the TA-03 profile."""
    return run_component(FeatureGroup.TRUNK, rgb, HYBRID_TRUNK_VERSION, _extract_hybrid_trunk)


def _extract_hybrid_trunk(rgb: RGBImage) -> ComponentResult[TrunkGeometry]:
    observation = segment_hybrid_trunk(rgb)
    mask = observation.result.masks.get("trunk")
    geometry = observation.geometry
    if geometry is None or mask is None:
        reason = observation.result.diagnostics.get("reason") or "no_visible_trunk"
        return ComponentResult(
            observation,
            FEATURE_IDS[TRUNK],
            np.zeros(len(FEATURE_IDS[TRUNK])),
            np.zeros(len(FEATURE_IDS[TRUNK]), dtype=bool),
            {"invalid_features": dict.fromkeys(FEATURE_IDS[TRUNK], reason)},
        )

    mask_reliable = observation.state.status in (
        SegmentationStatus.RELIABLE,
        SegmentationStatus.PARTIAL,
    )
    values, valid, diagnostics = measure_trunk_features(
        rgb,
        mask,
        evidence=TrunkFeatureEvidence(
            mask_reliable=mask_reliable,
            height_reliable=geometry.observed_height.quality == _MEASURED,
            base_reliable=geometry.base.quality == _MEASURED,
            bark_reliable=mask_reliable,
            width_reliable=geometry.width.quality == _MEASURED,
            centerline_reliable=geometry.centerline.quality == _MEASURED,
            topology_reliable=observation.result.diagnostics["lower_topology_observable"],
            supported_rows=~(mask[:, 0] | mask[:, -1]),
        ),
    )
    return ComponentResult(observation, FEATURE_IDS[TRUNK], values, valid, diagnostics)


def _adapt_hybrid_observation(legacy: TrunkSegmentation) -> ComponentSegmentation[TrunkGeometry]:
    source = legacy.diagnostics
    raw_status = source.get("status")
    raw_reason = source.get("reason")
    raw_backend = source.get("backend", "paired_trace")
    legacy_confidence = _finite_number(legacy.confidence)
    confidence = (
        legacy_confidence if legacy_confidence is not None and 0 <= legacy_confidence <= 1 else None
    )
    diagnostics = {
        "legacy_status": raw_status if isinstance(raw_status, str) else None,
        "legacy_backend": raw_backend if isinstance(raw_backend, str) else None,
        "legacy_reason": raw_reason if isinstance(raw_reason, str) else None,
        "legacy_nominal_expected_height_px": _finite_number(legacy.expected_height),
        "legacy_expected_height_confidence": _finite_number(
            source.get("expected_height_confidence")
        ),
        "expected_height_status": "a01_pending_no_canonical_estimate",
        "bark_profile_status": "a02_pending_no_canonical_bark_profile",
    }
    if confidence is None:
        diagnostics["confidence_reason"] = "invalid_legacy_confidence"

    mask = legacy.mask
    try:
        validate_mask(mask)
    except ValueError:
        return _rejected_hybrid(diagnostics, "invalid_hybrid_mask")

    reliable = raw_status == SegmentationStatus.RELIABLE.value
    if not reliable and raw_status != SegmentationStatus.UNCERTAIN.value:
        return _rejected_hybrid(diagnostics, "unexpected_hybrid_status")

    occupied = mask.any(axis=1)
    rows = np.flatnonzero(occupied)
    if not rows.size:
        if reliable:
            return _rejected_hybrid(diagnostics, "reliable_hybrid_has_empty_mask")
        return ComponentSegmentation(
            FeatureGroup.TRUNK,
            ComponentState(SegmentationStatus.UNCERTAIN, confidence, HYBRID_TRUNK_VERSION),
            SegmentationResult(
                {"trunk": mask}, {**diagnostics, "reason": "empty_hybrid_detection"}
            ),
        )

    top, bottom = int(rows[0]), int(rows[-1])
    left, right = horizontal_bounds(mask, rows)
    xmin, xmax = int(left.min()), int(right.max())
    bbox = (xmin, top, xmax - xmin + 1, bottom - top + 1)
    base, base_reason = _observed_endpoint(legacy.base, bottom, mask, reliable)
    upper, upper_reason = _observed_endpoint(legacy.upper, top, mask, reliable)

    side_touches = xmin == 0 or xmax == mask.shape[1] - 1
    extent_reliable = base.quality == upper.quality == _MEASURED
    row_geometry_reliable = reliable and not side_touches
    has_row_gap = not bool(occupied[top : bottom + 1].all())
    lower_topology_observable = extent_reliable and not side_touches and not has_row_gap

    geometry = TrunkGeometry(
        bbox=Measurement(bbox, _MEASURED if reliable else _UNRELIABLE),
        base=base,
        upper=upper,
        width=Measurement(
            float(np.median(right - left)), _MEASURED if row_geometry_reliable else _UNRELIABLE
        ),
        observed_height=Measurement(
            float(bottom - top + 1), _MEASURED if extent_reliable else _UNRELIABLE
        ),
        centerline=Measurement(
            tuple(
                (float(center), int(y)) for center, y in zip((left + right) / 2, rows, strict=True)
            ),
            _MEASURED if row_geometry_reliable and rows.size >= 2 else _UNRELIABLE,
        ),
    )
    diagnostics.update(
        geometry_sources={
            "bbox": "visible_mask_bounds",
            "base": "hybrid_legacy_base_validated_against_visible_mask",
            "upper": "hybrid_legacy_upper_validated_against_visible_mask",
            "width": "visible_mask_median_outer_coordinate_span",
            "centerline": "visible_mask_outer_coordinate_midpoints",
            "observed_height": "visible_mask_inclusive_span",
        },
        legacy_bbox_matches_mask=isinstance(legacy.bbox, tuple) and legacy.bbox == bbox,
        base_reason=base_reason,
        upper_reason=upper_reason,
        side_border_touched=side_touches,
        mask_has_empty_internal_rows=has_row_gap,
        lower_topology_observable=lower_topology_observable,
    )
    status = SegmentationStatus.UNCERTAIN
    if reliable:
        status = (
            SegmentationStatus.RELIABLE
            if lower_topology_observable and geometry.centerline.quality == _MEASURED
            else SegmentationStatus.PARTIAL
        )
    return ComponentSegmentation(
        FeatureGroup.TRUNK,
        ComponentState(status, confidence, HYBRID_TRUNK_VERSION),
        SegmentationResult({"trunk": mask}, diagnostics),
        geometry,
    )


def _observed_endpoint(
    point: Point | None, row: int, mask: BinaryMask, reliable: bool
) -> tuple[Measurement[Point], str | None]:
    if point is None:
        return Measurement(), "missing_legacy_endpoint"
    if (
        not isinstance(point, tuple)
        or len(point) != 2
        or not all(isinstance(v, Integral) and not isinstance(v, bool) for v in point)
    ):
        return Measurement(), "invalid_legacy_endpoint"
    x, y = map(int, point)
    height, width = mask.shape
    if not (0 <= x < width and 0 <= y < height):
        return Measurement(), "legacy_endpoint_outside_grid"

    # Retain the legacy conservative two-row border check independently of confidence.
    reason = None
    if y <= 1 or y >= height - 2 or x == 0 or x == width - 1:
        reason = "endpoint_at_image_border"
    elif y != row or not mask[y, x]:
        reason = "legacy_endpoint_not_supported_by_mask"
    elif not reliable:
        reason = "uncertain_hybrid_mask"
    return Measurement((x, y), _MEASURED if reason is None else _UNRELIABLE), reason


def _finite_number(value: object) -> float | None:
    return (
        float(value)
        if isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
        else None
    )


def _rejected_hybrid(
    diagnostics: dict[str, object], reason: str
) -> ComponentSegmentation[TrunkGeometry]:
    return ComponentSegmentation(
        FeatureGroup.TRUNK,
        ComponentState(SegmentationStatus.FAILED, version=HYBRID_TRUNK_VERSION),
        SegmentationResult({}, {**diagnostics, "reason": reason}),
    )
