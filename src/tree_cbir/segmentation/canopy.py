"""Versioned classical canopy ROI and foliage observation."""

from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np

from tree_cbir.component_contracts import (
    CanopyGeometry,
    ComponentResult,
    ComponentSegmentation,
    Measurement,
    MeasurementQuality,
    TrunkGeometry,
)
from tree_cbir.config import (
    FEATURE_GROUP_SLICES,
    FEATURE_IDS,
    IMAGE_HEIGHT,
    IMAGE_WIDTH,
    FeatureGroup,
)
from tree_cbir.extractor import ComponentInputs
from tree_cbir.features.canopy import CanopyFeatureEvidence, measure_canopy_features
from tree_cbir.models import (
    AlgorithmVersion,
    ComponentState,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)


@dataclass(frozen=True)
class CanopySegmentationConfig:
    """Report-based canopy ROI with experimental HSV and fallback settings."""

    config_version: str = "canopy-hsv-experimental-v2"
    trunk_bottom_margin_px: int = 0
    fallback_x_margin_fraction: float = 0.08
    fallback_y_bottom_fraction: float = 0.72
    fallback_roi_corroborated: bool = False
    hue_min_degrees: float = 25.0
    hue_max_degrees: float = 165.0
    saturation_min: float = 0.18
    value_min: float = 0.08
    morphology_kernel_size: int = 3
    minimum_component_area_px: int = 8

    def __post_init__(self) -> None:
        if not self.config_version.strip():
            raise ValueError("config_version must be nonempty")
        if not (
            isfinite(self.fallback_x_margin_fraction) and 0 < self.fallback_x_margin_fraction < 0.5
        ):
            raise ValueError("fallback_x_margin_fraction must be in (0, 0.5)")
        if not (
            isfinite(self.fallback_y_bottom_fraction) and 0 < self.fallback_y_bottom_fraction <= 1
        ):
            raise ValueError("fallback_y_bottom_fraction must be in (0, 1]")
        if not isinstance(self.fallback_roi_corroborated, bool):
            raise ValueError("fallback_roi_corroborated must be bool")
        if self.trunk_bottom_margin_px < 0:
            raise ValueError("trunk_bottom_margin_px must be non-negative")
        if not (0 <= self.hue_min_degrees <= self.hue_max_degrees <= 360):
            raise ValueError("hue bounds must be ordered physical degrees in [0, 360]")
        for value in (self.saturation_min, self.value_min):
            if not (isfinite(value) and 0 <= value <= 1):
                raise ValueError("HSV saturation and value thresholds must be in [0, 1]")
        if self.morphology_kernel_size < 1 or self.morphology_kernel_size % 2 == 0:
            raise ValueError("morphology_kernel_size must be a positive odd integer")
        if self.minimum_component_area_px < 1:
            raise ValueError("minimum_component_area_px must be positive")


def observe_canopy(
    rgb: RGBImage,
    inputs: ComponentInputs,
    *,
    version: AlgorithmVersion,
    config: CanopySegmentationConfig = CanopySegmentationConfig(),
) -> ComponentResult[CanopyGeometry]:
    """Create one ROI and a provisional foliage mask, then measure X9–X16.

    The trunk-independent ROI is retained as an estimated candidate unless
    independent evidence explicitly corroborates it. An empty threshold result
    is unknown, never a confirmed leafless observation.
    """
    _validate_rgb(rgb)
    roi, roi_quality, roi_source = _select_roi(inputs.trunk, config)
    trunk_mask = inputs.trunk.result.masks.get("trunk") if inputs.trunk is not None else None
    foliage = _foliage_mask(rgb, roi, trunk_mask, config)
    ys, xs = np.nonzero(foliage)
    mask_quality = roi_quality == MeasurementQuality.MEASURED
    clipped = bool(
        foliage[0, :].any() or foliage[-1, :].any() or foliage[:, 0].any() or foliage[:, -1].any()
    )
    if xs.size:
        bbox_quality = MeasurementQuality.MEASURED if mask_quality else MeasurementQuality.ESTIMATED
        bbox = Measurement(
            (
                int(xs.min()),
                int(ys.min()),
                int(xs.max() - xs.min() + 1),
                int(ys.max() - ys.min() + 1),
            ),
            bbox_quality,
        )
        status = SegmentationStatus.PARTIAL
    else:
        bbox = Measurement()
        status = SegmentationStatus.UNCERTAIN

    evidence = CanopyFeatureEvidence(
        roi_reliable=mask_quality,
        foliage_reliable=bool(xs.size and mask_quality),
        geometry_reliable=bool(xs.size and mask_quality and not clipped),
        clipped=clipped,
    )
    values, valid, diagnostics = measure_canopy_features(
        rgb,
        foliage,
        roi,
        evidence=evidence,
    )
    diagnostics.update(
        {
            "roi_source": roi_source,
            "roi_quality": roi_quality.value,
            "segmentation_status": "provisional",
            "config_version": config.config_version,
        }
    )
    geometry = CanopyGeometry(roi_quality, bbox)
    segmentation = ComponentSegmentation(
        FeatureGroup.CANOPY,
        ComponentState(status, version=version),
        SegmentationResult({"canopy_roi": roi, "canopy": foliage}, diagnostics),
        geometry,
    )
    positions = FEATURE_GROUP_SLICES[FeatureGroup.CANOPY]
    return ComponentResult(
        segmentation,
        FEATURE_IDS[positions],
        values,
        valid,
        {"roi_source": roi_source, "config_version": config.config_version},
    )


def _select_roi(
    trunk: ComponentSegmentation[TrunkGeometry] | None,
    config: CanopySegmentationConfig,
) -> tuple[np.ndarray, MeasurementQuality, str]:
    roi = np.zeros((IMAGE_HEIGHT, IMAGE_WIDTH), dtype=bool)
    upper = trunk.geometry.upper if trunk is not None and trunk.geometry is not None else None
    if (
        upper is not None
        and upper.quality == MeasurementQuality.MEASURED
        and upper.value is not None
        and trunk.state.status in (SegmentationStatus.RELIABLE, SegmentationStatus.PARTIAL)
    ):
        _, upper_y = upper.value
        bottom = min(IMAGE_HEIGHT, int(np.floor(upper_y)) + config.trunk_bottom_margin_px + 1)
        if bottom >= 2:
            roi[:bottom, :] = True
            return roi, MeasurementQuality.MEASURED, "measured_trunk_upper"

    left = int(round(IMAGE_WIDTH * config.fallback_x_margin_fraction))
    right = IMAGE_WIDTH - left
    bottom = int(round(IMAGE_HEIGHT * config.fallback_y_bottom_fraction))
    if right <= left or bottom <= 0:
        raise ValueError("configured fallback ROI is empty")
    roi[:bottom, left:right] = True
    quality = (
        MeasurementQuality.MEASURED
        if config.fallback_roi_corroborated
        else MeasurementQuality.ESTIMATED
    )
    source = (
        "corroborated_trunk_independent_fallback"
        if config.fallback_roi_corroborated
        else "uncalibrated_trunk_independent_fallback"
    )
    return roi, quality, source


def _foliage_mask(
    rgb: RGBImage,
    roi: np.ndarray,
    trunk_mask: np.ndarray | None,
    config: CanopySegmentationConfig,
) -> np.ndarray:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue_degrees = hsv[:, :, 0].astype(np.float32) * 2.0
    saturation = hsv[:, :, 1].astype(np.float32) / 255.0
    value = hsv[:, :, 2].astype(np.float32) / 255.0
    foliage = (
        roi
        & (hue_degrees >= config.hue_min_degrees)
        & (hue_degrees <= config.hue_max_degrees)
        & (saturation >= config.saturation_min)
        & (value >= config.value_min)
    )
    if trunk_mask is not None:
        foliage &= ~trunk_mask

    kernel_size = config.morphology_kernel_size
    if kernel_size > 1:
        kernel = np.ones((kernel_size, kernel_size), dtype=np.uint8)
        mask_u8 = foliage.astype(np.uint8)
        mask_u8 = cv2.morphologyEx(mask_u8, cv2.MORPH_CLOSE, kernel)
        mask_u8 = cv2.morphologyEx(mask_u8, cv2.MORPH_OPEN, kernel)
        foliage = mask_u8.astype(bool) & roi
        if trunk_mask is not None:
            foliage &= ~trunk_mask

    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        foliage.astype(np.uint8), connectivity=8
    )
    if count <= 1:
        return np.zeros(foliage.shape, dtype=bool)
    keep = stats[1:, cv2.CC_STAT_AREA] >= config.minimum_component_area_px
    return np.isin(labels, np.flatnonzero(keep) + 1)


def _validate_rgb(rgb: RGBImage) -> None:
    if (
        not isinstance(rgb, np.ndarray)
        or rgb.shape != (IMAGE_HEIGHT, IMAGE_WIDTH, 3)
        or rgb.dtype != np.uint8
    ):
        raise ValueError("expected canonical RGB uint8 image (1024, 768, 3)")
