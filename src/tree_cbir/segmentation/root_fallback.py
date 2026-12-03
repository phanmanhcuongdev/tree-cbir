"""Estimated root-search geometry from visible trunk pixels; never measured evidence."""

from dataclasses import dataclass
from math import ceil, isfinite

import cv2
import numpy as np

from ..component_contracts import validate_mask


@dataclass(frozen=True)
class EstimatedRootConfig:
    min_component_pixels: int = 64
    base_band_fraction: float = 0.15
    min_band_rows: int = 8
    max_width_fraction: float = 0.25

    def __post_init__(self):
        for value in (self.min_component_pixels, self.min_band_rows):
            if type(value) is not int or value < 1:
                raise ValueError("estimated root support limits must be positive integers")
        for value in (self.base_band_fraction, self.max_width_fraction):
            if not isfinite(value) or not 0 < value <= 1:
                raise ValueError("estimated root fractions must be finite and in (0, 1]")


def estimate_visible_base(mask, config: EstimatedRootConfig):
    """Use only a connected visible mask, without source-image names or annotations.

    The largest supported component supplies its lowest visible point and median
    lower-band row span. Clipped, noisy or partial observations remain estimates;
    this function cannot qualify a biological base or representative trunk width.
    """
    validate_mask(mask)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        mask.astype(np.uint8), connectivity=8
    )
    if count <= 1:
        return None
    label = int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) + 1
    x, y, width, height, area = (int(value) for value in stats[label])
    if area < config.min_component_pixels or height < config.min_band_rows:
        return None
    component = labels == label
    bottom = y + height - 1
    band_rows = max(config.min_band_rows, ceil(height * config.base_band_fraction))
    spans = []
    for row in component[max(y, bottom - band_rows + 1) : bottom + 1]:
        columns = np.flatnonzero(row)
        if columns.size:
            spans.append(int(columns[-1] - columns[0] + 1))
    observed_width = float(np.median(spans))
    if observed_width > mask.shape[1] * config.max_width_fraction:
        return None
    base_x = float(np.median(np.flatnonzero(component[bottom])))
    return {
        "base": (base_x, float(bottom)),
        "width": observed_width,
        "quality": "estimated",
        "visible_component_pixels": area,
        "visible_component_bbox": (x, y, width, height),
        "band_rows": band_rows,
        "touches_frame": bool(
            component[0].any()
            or component[-1].any()
            or component[:, 0].any()
            or component[:, -1].any()
        ),
    }
