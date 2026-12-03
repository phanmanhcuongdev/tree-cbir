"""Trunk feature math and the historical HSV replay entry point."""

from dataclasses import dataclass
from math import atan, degrees, isfinite

import cv2
import numpy as np
from numpy.typing import NDArray

from tree_cbir.config import FEATURE_IDS, TRUNK
from tree_cbir.models import BinaryMask, RGBImage
from tree_cbir.utils.color import rgb_to_hsv
from tree_cbir.utils.geometry import horizontal_bounds, horizontal_runs
from tree_cbir.utils.morphology import skeleton

LAB_BARK_PROFILE = "lab_d65_median_v1"
_TRUNK_IDS = FEATURE_IDS[TRUNK]


@dataclass(frozen=True)
class TrunkFeatureEvidence:
    """Trust supplied by the observer for each measurement family.

    A missing flag leaves the corresponding evidence unverified. Set
    `confirmed_absent` only for a trustworthy search with an explicit empty
    mask. Row support applies to X4–X7. If omitted, every nonempty mask row
    is eligible. X8 uses the full mask and its own topology quality.
    """

    mask_reliable: bool = False
    confirmed_absent: bool = False
    height_reliable: bool = False
    base_reliable: bool = False
    bark_reliable: bool = False
    width_reliable: bool = False
    centerline_reliable: bool = False
    topology_reliable: bool = False
    supported_rows: NDArray[np.bool_] | None = None


def measure_trunk_features(
    rgb: RGBImage | None,
    mask: BinaryMask | None,
    *,
    evidence: TrunkFeatureEvidence,
    expected_height_px: float | None = None,
    bark_profile: str | None = None,
) -> tuple[NDArray[np.float64], NDArray[np.bool_], dict[str, object]]:
    """Measure X0–X8 on an already observed mask and return per-feature validity.

    Supply expected height only when its estimate is trustworthy. The caller
    assesses which measurements clipping or occlusion compromises. Small grids
    are accepted for formula tests. The shared component boundary validates
    the canonical grid separately.
    """
    values = np.zeros(len(_TRUNK_IDS), dtype=np.float64)
    valid = np.zeros(len(_TRUNK_IDS), dtype=bool)
    invalid = dict.fromkeys(_TRUNK_IDS, "no_visible_trunk")
    diagnostics: dict[str, object] = {"invalid_features": invalid}

    if not isinstance(mask, np.ndarray) or mask.ndim != 2 or mask.dtype != bool or not mask.size:
        invalid.update(dict.fromkeys(_TRUNK_IDS, "invalid_mask"))
        return values, valid, diagnostics
    if isinstance(rgb, np.ndarray) and rgb.ndim >= 2 and rgb.shape[:2] != mask.shape:
        invalid.update(dict.fromkeys(_TRUNK_IDS, "mask_image_shape_mismatch"))
        return values, valid, diagnostics

    occupied_rows = np.flatnonzero(mask.any(axis=1))
    if evidence.confirmed_absent and occupied_rows.size:
        invalid.update(dict.fromkeys(_TRUNK_IDS, "inconsistent_absence"))
        return values, valid, diagnostics
    if not evidence.mask_reliable:
        invalid.update(dict.fromkeys(_TRUNK_IDS, "unreliable_mask"))
        return values, valid, diagnostics
    if not occupied_rows.size and not evidence.confirmed_absent:
        invalid.update(dict.fromkeys(_TRUNK_IDS, "unknown_empty_mask"))
        return values, valid, diagnostics

    # The extent includes occluded rows between observed endpoints.
    height = 0
    if occupied_rows.size:
        top, base = int(occupied_rows[0]), int(occupied_rows[-1])
        height = base - top + 1
    if evidence.height_reliable or evidence.confirmed_absent:
        diagnostics["observed_height_px"] = height
        if expected_height_px is None:
            invalid["X0"] = "missing_expected_height"
        elif not isfinite(expected_height_px) or expected_height_px <= 0:
            invalid["X0"] = "invalid_expected_height"
        else:
            diagnostics["expected_height_px"] = float(expected_height_px)
            ratio = height / float(expected_height_px)
            if isfinite(ratio):
                values[0], valid[0] = ratio, True
                if ratio > 1:
                    diagnostics["height_ratio_above_one"] = True
            else:
                invalid["X0"] = "nonfinite_height_ratio"
    else:
        invalid["X0"] = "unreliable_observed_height"
    if evidence.confirmed_absent:
        if valid[0]:
            del invalid["X0"]
        return values, valid, diagnostics

    if not evidence.bark_reliable:
        invalid.update(dict.fromkeys(_TRUNK_IDS[1:4], "unreliable_bark"))
    elif bark_profile != LAB_BARK_PROFILE:
        invalid.update(dict.fromkeys(_TRUNK_IDS[1:4], "bark_profile_unavailable"))
    elif not isinstance(rgb, np.ndarray) or rgb.shape != (*mask.shape, 3) or rgb.dtype != np.uint8:
        invalid.update(dict.fromkeys(_TRUNK_IDS[1:4], "invalid_or_missing_rgb"))
    else:
        values[1:4] = _median_bark_lab(rgb[mask])
        valid[1:4] = True
        diagnostics["bark_profile"] = bark_profile

    _measure_trunk_rows(mask, occupied_rows, height, evidence, values, valid, invalid, diagnostics)
    if evidence.height_reliable and evidence.base_reliable and evidence.topology_reliable:
        values[8] = _lower_junction_count(skeleton(mask), top + base)
        valid[8] = True
    else:
        invalid["X8"] = "unreliable_lower_topology_or_extent"

    for feature_id, is_valid in zip(_TRUNK_IDS, valid, strict=True):
        if is_valid:
            del invalid[feature_id]
    return values, valid, diagnostics


def _median_bark_lab(pixels: RGBImage) -> NDArray[np.float64]:
    normalized = pixels.reshape(-1, 1, 3).astype(np.float32) / 255.0
    lab = cv2.cvtColor(normalized, cv2.COLOR_RGB2Lab).reshape(-1, 3)
    return np.median(lab.astype(np.float64), axis=0)


def _measure_trunk_rows(
    mask: BinaryMask,
    occupied_rows: NDArray[np.intp],
    height: int,
    evidence: TrunkFeatureEvidence,
    values: NDArray[np.float64],
    valid: NDArray[np.bool_],
    invalid: dict[str, str],
    diagnostics: dict[str, object],
) -> None:
    rows = occupied_rows
    support = evidence.supported_rows
    if support is not None:
        if not isinstance(support, np.ndarray) or support.shape != (mask.shape[0],):
            invalid.update(dict.fromkeys(_TRUNK_IDS[4:8], "invalid_row_support"))
            return
        if support.dtype != bool:
            invalid.update(dict.fromkeys(_TRUNK_IDS[4:8], "invalid_row_support"))
            return
        rows = occupied_rows[support[occupied_rows]]
    diagnostics["supported_row_count"] = int(rows.size)
    if not rows.size:
        invalid.update(dict.fromkeys(_TRUNK_IDS[4:8], "no_supported_rows"))
        return

    left, right = horizontal_bounds(mask, rows)
    if evidence.width_reliable:
        width = float(np.median(right - left))
        diagnostics["median_width_px"] = width
        values[4], valid[4] = width / mask.shape[1], True
    else:
        invalid["X4"] = "unreliable_width"

    if evidence.centerline_reliable and rows.size >= 2:
        centers = (left + right) * 0.5
        y_centered = rows - rows.mean()
        x_centered = centers - centers.mean()
        slope = float((y_centered @ x_centered) / (y_centered @ y_centered))
        values[5], valid[5] = abs(degrees(atan(slope))), True
        if evidence.height_reliable and rows.size >= 3:
            residuals = x_centered - slope * y_centered
            values[6], valid[6] = np.sqrt(np.mean(residuals**2)) / height, True
        else:
            invalid["X6"] = (
                "insufficient_centerline_rows" if rows.size < 3 else "unreliable_observed_height"
            )
    else:
        reason = (
            "insufficient_centerline_rows"
            if evidence.centerline_reliable
            else "unreliable_centerline"
        )
        invalid["X5"] = invalid["X6"] = reason

    if evidence.base_reliable and evidence.height_reliable:
        # Exact comparison of 0.15 and 0.60 prevents rounding away boundary rows.
        distance = 100 * (occupied_rows[-1] - rows)
        in_band = (15 * height <= distance) & (distance <= 60 * height)
        if in_band.any():
            run_counts = [len(horizontal_runs(mask, y)) for y in rows[in_band]]
            values[7], valid[7] = np.median(run_counts), True
        else:
            invalid["X7"] = "no_supported_basal_rows"
    else:
        invalid["X7"] = "unreliable_base_or_extent"


def _lower_junction_count(trunk_skeleton: BinaryMask, twice_midpoint_y: int) -> int:
    """Count A07/A08 graph-connected junction clusters by centroid row."""
    pixels = set(zip(*np.nonzero(trunk_skeleton), strict=True))
    adjacency = {pixel: _skeleton_neighbors(pixel, pixels) for pixel in pixels}
    junctions = {pixel for pixel, neighbors in adjacency.items() if len(neighbors) >= 3}

    count = 0
    while junctions:
        cluster = [junctions.pop()]
        for pixel in cluster:
            adjacent_junctions = adjacency[pixel] & junctions
            cluster.extend(adjacent_junctions)
            junctions.difference_update(adjacent_junctions)
        if 2 * sum(int(y) for y, _ in cluster) >= twice_midpoint_y * len(cluster):
            count += 1
    return count


def _skeleton_neighbors(
    pixel: tuple[int, int], pixels: set[tuple[int, int]]
) -> set[tuple[int, int]]:
    y, x = pixel
    neighbors = set()
    for dy, dx in ((-1, 0), (0, -1), (0, 1), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)):
        neighbor = (y + dy, x + dx)
        if neighbor not in pixels:
            continue
        if dy and dx and ((y + dy, x) in pixels or (y, x + dx) in pixels):
            continue
        neighbors.add(neighbor)
    return neighbors


def extract_trunk_features(rgb, mask, expected_height):
    """Keep the historical HSV values and geometry for experiment replay."""
    values = np.zeros(9)
    valid = np.zeros(9, dtype=bool)
    ys = np.where(mask.any(axis=1))[0]
    if not len(ys) or expected_height <= 0:
        return values, valid, {"semantic": "uncertain"}
    height = ys[-1] - ys[0] + 1
    values[0] = height / expected_height
    valid[0] = True
    hsv = rgb_to_hsv(rgb)
    pixels = hsv[mask]
    if len(pixels):
        values[1:4] = np.median(pixels, axis=0)
        valid[1:4] = True
    sample = np.linspace(ys[0], ys[-1], min(20, len(ys)), dtype=int)
    centers = []
    widths = []
    runs = []
    for y in sample:
        r = horizontal_runs(mask, y)
        if r:
            left = min(a for a, b in r)
            right = max(b for a, b in r)
            widths.append(right - left)
            centers.append((y, (left + right) / 2))
            runs.append(len(r))
    if widths:
        values[4] = np.median(widths) / mask.shape[1]
        valid[4] = True
    if len(centers) >= 2:
        y, x = np.array(centers).T
        a, b = np.polyfit(y, x, 1)
        res = x - (a * y + b)
        values[5] = abs(np.degrees(np.arctan(a)))
        values[6] = np.sqrt(np.mean(res**2)) / height
        valid[5:7] = True
    if runs:
        values[7] = np.median(runs)
        valid[7] = True
    sk = skeleton(mask)
    lower = sk[int((ys[0] + ys[-1]) / 2) :]
    n = cv2.filter2D(lower.astype(np.uint8), -1, np.ones((3, 3), np.uint8))
    values[8] = int(((n >= 4) & lower).sum() > 0)
    valid[8] = True
    return values, valid, {"semantic": "clearly visible" if values[0] > 0.6 else "partial"}
