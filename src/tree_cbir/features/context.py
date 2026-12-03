"""Context measurements from full-image color, edge and line evidence."""

from dataclasses import dataclass
from math import hypot

import numpy as np
from skimage.draw import line

from ..component_contracts import ComponentResult, MeasurementQuality, validate_image
from ..config import CONTEXT, FEATURE_IDS, FeatureGroup
from ..models import SegmentationStatus
from ..utils.color import rgb_to_gray, rgb_to_hsv
from ..utils.edges import canny, hough_lines


@dataclass(frozen=True)
class HSVBand:
    """Closed intervals in degrees and fractions. Reversed hue bounds wrap around zero."""

    hue: tuple[float, float]
    saturation: tuple[float, float]
    value: tuple[float, float]

    def __post_init__(self):
        h0, h1 = self.hue
        if not (0 <= h0 <= 360 and 0 <= h1 <= 360):
            raise ValueError("invalid hue bounds")
        for low, high in (self.saturation, self.value):
            if not 0 <= low <= high <= 1:
                raise ValueError("invalid S/V bounds")

    def select(self, h, s, v):
        lo, hi = self.hue
        hue = (h >= lo) & (h <= hi) if lo <= hi else (h >= lo) | (h <= hi)
        return (
            hue
            & (s >= self.saturation[0])
            & (s <= self.saturation[1])
            & (v >= self.value[0])
            & (v <= self.value[1])
        )


@dataclass(frozen=True)
class ContextConfig:
    version: str
    colors: dict[str, HSVBand]
    min_pixels: int
    canny_low: int
    canny_high: int
    line_votes: int

    def __post_init__(self):
        if not self.version.strip() or self.min_pixels < 1 or self.line_votes < 1:
            raise ValueError("invalid context profile")
        if not 0 <= self.canny_low < self.canny_high:
            raise ValueError("invalid Canny thresholds")


def line_density(segments, mask):
    """Count each undirected in-region raster link once, including partial lines."""
    links = set()
    if segments is not None:
        for x1, y1, x2, y2 in segments.reshape(-1, 4):
            start, end = sorted(((y1, x1), (y2, x2)))
            yy, xx = line(*start, *end)
            points = list(zip(yy, xx, strict=True))
            for a, b in zip(points, points[1:]):
                if mask[a] and mask[b]:
                    links.add(tuple(sorted((a, b))))
    return sum(hypot(a[0] - b[0], a[1] - b[1]) for a, b in links) / np.count_nonzero(mask)


def measure_context_features(rgb, observation, config: ContextConfig):
    validate_image(rgb)
    if observation.group != FeatureGroup.CONTEXT:
        raise ValueError("expected context observation")
    ids = FEATURE_IDS[CONTEXT]
    values = np.zeros(12)
    valid = np.zeros(12, dtype=bool)
    reasons = {}
    diagnostics = observation.result.diagnostics
    hsv = rgb_to_hsv(rgb)
    h = hsv[:, :, 0].astype(float) * 2
    s, v = hsv[:, :, 1] / 255, hsv[:, :, 2] / 255
    gray = rgb_to_gray(rgb)
    edges = canny(gray, config.canny_low, config.canny_high)
    segments = hough_lines(edges, config.line_votes)
    for offset, region, colors in (
        (0, "ground", ("green", "brown", "gray")),
        (6, "background", ("blue", "green", "white")),
    ):
        mask = observation.result.masks.get(region)
        region_quality = diagnostics.get(f"{region}_quality")
        trusted = (
            region_quality == MeasurementQuality.MEASURED.value
            if region_quality is not None
            else observation.state.status == SegmentationStatus.RELIABLE
            and not diagnostics.get("contamination_risk", False)
        )
        if (
            observation.state.status
            in (
                SegmentationStatus.FAILED,
                SegmentationStatus.UNAVAILABLE,
            )
            or not trusted
        ):
            reasons.update(dict.fromkeys(ids[offset : offset + 6], "unreliable_exclusion"))
            continue
        if mask is None or mask.sum() < config.min_pixels:
            reasons.update(dict.fromkeys(ids[offset : offset + 6], "insufficient_region"))
            continue
        for i, color in enumerate(colors, offset):
            band = config.colors.get(color)
            if band is None:
                reasons[ids[i]] = "color_predicate_unavailable"
            else:
                values[i] = band.select(h[mask], s[mask], v[mask]).mean()
                valid[i] = True
        values[offset + 3 : offset + 6] = (
            gray[mask].var(),
            edges[mask].mean(),
            line_density(segments, mask),
        )
        valid[offset + 3 : offset + 6] = True
    return ComponentResult(
        observation,
        ids,
        values,
        valid,
        {
            "config_version": config.version,
            "invalid_features": reasons,
            "independent_exclusions": diagnostics.get("independent_exclusions", {}),
            "independent_exclusion_source": diagnostics.get("independent_exclusion_source", ""),
        },
    )
