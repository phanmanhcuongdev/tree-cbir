"""Versioned classical woody-branch observation on the selected canopy ROI."""

from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np
from skimage.morphology import skeletonize

from tree_cbir.component_contracts import (
    BranchGeometry,
    CanopyGeometry,
    ComponentResult,
    ComponentSegmentation,
    Measurement,
    MeasurementQuality,
)
from tree_cbir.config import FEATURE_GROUP_SLICES, FEATURE_IDS, FeatureGroup
from tree_cbir.extractor import ComponentInputs
from tree_cbir.features.branch import BranchFeatureEvidence, measure_branch_features
from tree_cbir.models import (
    AlgorithmVersion,
    ComponentState,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)


@dataclass(frozen=True)
class BranchSegmentationConfig:
    """Experimental bark-color thresholds; values require real-image calibration."""

    config_version: str = "branch-hsv-experimental-v1"
    hue_min_degrees: float = 0.0
    hue_max_degrees: float = 55.0
    saturation_min: float = 0.25
    value_min: float = 0.08
    value_max: float = 0.72
    morphology_kernel_size: int = 3
    minimum_component_area_px: int = 3
    trunk_exclusion_kernel_size: int = 3
    foliage_exclusion_kernel_size: int = 3

    def __post_init__(self) -> None:
        if not self.config_version.strip():
            raise ValueError("config_version must be nonempty")
        if not (0 <= self.hue_min_degrees <= self.hue_max_degrees <= 360):
            raise ValueError("hue bounds must be ordered physical degrees in [0, 360]")
        if not (isfinite(self.saturation_min) and 0 <= self.saturation_min <= 1):
            raise ValueError("saturation_min must be in [0, 1]")
        if not (
            isfinite(self.value_min)
            and isfinite(self.value_max)
            and 0 <= self.value_min <= self.value_max <= 1
        ):
            raise ValueError("value bounds must be ordered in [0, 1]")
        for size in (
            self.morphology_kernel_size,
            self.trunk_exclusion_kernel_size,
            self.foliage_exclusion_kernel_size,
        ):
            if size < 1 or size % 2 == 0:
                raise ValueError("morphology kernel sizes must be positive odd integers")
        if self.minimum_component_area_px < 1:
            raise ValueError("minimum_component_area_px must be positive")


def observe_branch(
    rgb: RGBImage,
    inputs: ComponentInputs,
    *,
    version: AlgorithmVersion,
    config: BranchSegmentationConfig = BranchSegmentationConfig(),
) -> ComponentResult[BranchGeometry]:
    """Segment candidate woody pixels and skeletonize them within canopy's ROI."""
    _validate_rgb(rgb)
    positions = FEATURE_GROUP_SLICES[FeatureGroup.BRANCH]
    feature_ids = FEATURE_IDS[positions]
    canopy = inputs.canopy
    roi = canopy.result.masks.get("canopy_roi") if canopy is not None else None
    geometry = canopy.geometry if canopy is not None else None
    if not _is_bool_mask(roi) or not isinstance(geometry, CanopyGeometry) or not roi.any():
        return _unavailable(version, feature_ids, "canopy_roi_unavailable")

    roi_quality = geometry.roi_quality
    foliage = canopy.result.masks.get("canopy")
    trunk_mask = inputs.trunk.result.masks.get("trunk") if inputs.trunk is not None else None
    branch_mask = _wood_mask(rgb, roi, foliage, trunk_mask, config)
    skeleton = skeletonize(branch_mask)
    measured_roi = roi_quality == MeasurementQuality.MEASURED
    if branch_mask.any():
        state = ComponentState(SegmentationStatus.PARTIAL, version=version)
        skeleton_quality = (
            MeasurementQuality.MEASURED if measured_roi else MeasurementQuality.ESTIMATED
        )
        skeleton_measurement = Measurement(skeleton, skeleton_quality)
    else:
        state = ComponentState(SegmentationStatus.UNCERTAIN, version=version)
        skeleton_measurement = Measurement()

    evidence = BranchFeatureEvidence(
        roi_reliable=measured_roi,
        branch_reliable=bool(branch_mask.any() and measured_roi),
        skeleton_reliable=bool(skeleton.any() and measured_roi),
        topology_reliable=bool(skeleton.any() and measured_roi),
    )
    values, valid, diagnostics = measure_branch_features(
        branch_mask,
        roi,
        skeleton if skeleton.any() else None,
        evidence=evidence,
    )
    roi_source = canopy.result.diagnostics.get("roi_source", "unspecified")
    diagnostics.update(
        {
            "roi_source": roi_source,
            "roi_quality": roi_quality.value,
            "segmentation_status": "provisional",
            "config_version": config.config_version,
        }
    )
    segmentation = ComponentSegmentation(
        FeatureGroup.BRANCH,
        state,
        SegmentationResult({"branch": branch_mask}, diagnostics),
        BranchGeometry(
            skeleton_measurement,
            canopy_roi_used=roi.copy(),
            independent_topology=False,
        ),
    )
    return ComponentResult(
        segmentation,
        feature_ids,
        values,
        valid,
        {"roi_source": roi_source, "config_version": config.config_version},
    )


def _wood_mask(
    rgb: RGBImage,
    roi: np.ndarray,
    foliage_mask: np.ndarray | None,
    trunk_mask: np.ndarray | None,
    config: BranchSegmentationConfig,
) -> np.ndarray:
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    hue_degrees = hsv[:, :, 0].astype(np.float32) * 2.0
    saturation = hsv[:, :, 1].astype(np.float32) / 255.0
    value = hsv[:, :, 2].astype(np.float32) / 255.0
    wood = (
        roi
        & (hue_degrees >= config.hue_min_degrees)
        & (hue_degrees <= config.hue_max_degrees)
        & (saturation >= config.saturation_min)
        & (value >= config.value_min)
        & (value <= config.value_max)
    )
    if foliage_mask is not None:
        wood &= ~_dilate(foliage_mask, config.foliage_exclusion_kernel_size)
    if trunk_mask is not None:
        wood &= ~_dilate(trunk_mask, config.trunk_exclusion_kernel_size)

    kernel_size = config.morphology_kernel_size
    if kernel_size > 1:
        kernel = np.ones((kernel_size, kernel_size), dtype=np.uint8)
        wood = cv2.morphologyEx(wood.astype(np.uint8), cv2.MORPH_CLOSE, kernel).astype(bool)
        wood &= roi
        if foliage_mask is not None:
            wood &= ~_dilate(foliage_mask, config.foliage_exclusion_kernel_size)
        if trunk_mask is not None:
            wood &= ~_dilate(trunk_mask, config.trunk_exclusion_kernel_size)

    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        wood.astype(np.uint8), connectivity=8
    )
    if count <= 1:
        return np.zeros(wood.shape, dtype=bool)
    keep = stats[1:, cv2.CC_STAT_AREA] >= config.minimum_component_area_px
    return np.isin(labels, np.flatnonzero(keep) + 1)


def _dilate(mask: np.ndarray, size: int) -> np.ndarray:
    return cv2.dilate(mask.astype(np.uint8), np.ones((size, size), dtype=np.uint8)).astype(bool)


def _unavailable(
    version: AlgorithmVersion, feature_ids: tuple[str, ...], reason: str
) -> ComponentResult[BranchGeometry]:
    segmentation = ComponentSegmentation(
        FeatureGroup.BRANCH,
        ComponentState(SegmentationStatus.UNAVAILABLE, version=version),
        SegmentationResult({}, {"reason": reason}),
    )
    return ComponentResult(
        segmentation,
        feature_ids,
        np.zeros(len(feature_ids), dtype=np.float64),
        np.zeros(len(feature_ids), dtype=bool),
        {"reason": reason},
    )


def _is_bool_mask(mask: object) -> bool:
    return isinstance(mask, np.ndarray) and mask.shape == (1024, 768) and mask.dtype == np.bool_


def _validate_rgb(rgb: RGBImage) -> None:
    if not isinstance(rgb, np.ndarray) or rgb.shape != (1024, 768, 3) or rgb.dtype != np.uint8:
        raise ValueError("expected canonical RGB uint8 image (1024, 768, 3)")
