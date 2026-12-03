"""Canopy feature math on already observed foliage and ROI masks."""

from dataclasses import dataclass
from math import pi

import cv2
import numpy as np
from numpy.typing import NDArray

from tree_cbir.config import CANOPY, FEATURE_IDS
from tree_cbir.models import BinaryMask, RGBImage

_CANOPY_IDS = FEATURE_IDS[CANOPY]


@dataclass(frozen=True)
class CanopyFeatureEvidence:
    """Reliability supplied by the canopy observer, not inferred from masks."""

    roi_reliable: bool = False
    foliage_reliable: bool = False
    geometry_reliable: bool = False
    confirmed_absent: bool = False
    clipped: bool = False


def measure_canopy_features(
    rgb: RGBImage | None,
    foliage_mask: BinaryMask | None,
    roi_mask: BinaryMask | None,
    *,
    evidence: CanopyFeatureEvidence,
) -> tuple[NDArray[np.float64], NDArray[np.bool_], dict[str, object]]:
    """Measure X9–X16 without changing or repairing the supplied masks.

    Small grids are accepted for formula tests. The shared component boundary
    is responsible for enforcing the canonical image dimensions.
    """
    values = np.zeros(len(_CANOPY_IDS), dtype=np.float64)
    valid = np.zeros(len(_CANOPY_IDS), dtype=bool)
    invalid = dict.fromkeys(_CANOPY_IDS, "unobserved_canopy")
    diagnostics: dict[str, object] = {"invalid_features": invalid}

    if not _is_bool_mask(foliage_mask) or not _is_bool_mask(roi_mask):
        invalid.update(dict.fromkeys(_CANOPY_IDS, "invalid_mask"))
        return values, valid, diagnostics
    if foliage_mask.shape != roi_mask.shape:
        invalid.update(dict.fromkeys(_CANOPY_IDS, "mask_shape_mismatch"))
        return values, valid, diagnostics
    if rgb is not None and (
        not isinstance(rgb, np.ndarray)
        or rgb.dtype != np.uint8
        or rgb.ndim != 3
        or rgb.shape != (*foliage_mask.shape, 3)
    ):
        invalid.update(dict.fromkeys(_CANOPY_IDS, "invalid_or_mismatched_rgb"))
        return values, valid, diagnostics
    if np.any(foliage_mask & ~roi_mask):
        invalid.update(dict.fromkeys(_CANOPY_IDS, "foliage_outside_roi"))
        return values, valid, diagnostics
    if evidence.confirmed_absent and foliage_mask.any():
        invalid.update(dict.fromkeys(_CANOPY_IDS, "inconsistent_absence"))
        return values, valid, diagnostics

    roi_area = int(np.count_nonzero(roi_mask))
    foliage_area = int(np.count_nonzero(foliage_mask))
    if not evidence.roi_reliable or roi_area == 0:
        invalid["X9"] = "unreliable_or_empty_roi"
    elif evidence.foliage_reliable or evidence.confirmed_absent:
        values[0] = foliage_area / roi_area
        valid[0] = True
        diagnostics["roi_area_px"] = roi_area
        diagnostics["foliage_area_px"] = foliage_area
        del invalid["X9"]
    else:
        invalid["X9"] = "unreliable_foliage_observation"

    if not foliage_area or not evidence.foliage_reliable:
        reason = "empty_foliage_mask" if not foliage_area else "unreliable_foliage_observation"
        invalid.update(dict.fromkeys(_CANOPY_IDS[1:4], reason))
    elif rgb is None:
        invalid.update(dict.fromkeys(_CANOPY_IDS[1:4], "missing_rgb"))
    else:
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        pixels = hsv[foliage_mask]
        hue = pixels[:, 0].astype(np.float64) * 2.0
        saturation = pixels[:, 1].astype(np.float64) / 255.0
        value = pixels[:, 2].astype(np.float64) / 255.0
        if np.all(pixels[:, 1] == 0):
            invalid["X10"] = "achromatic_foliage"
        else:
            values[1] = float(np.mean(hue))
            valid[1] = True
            diagnostics["hue_wraparound_possible"] = bool(
                np.ptp(hue) > 180.0 and np.any(hue < 30.0) and np.any(hue > 330.0)
            )
            del invalid["X10"]
        values[2] = float(np.mean(saturation))
        values[3] = float(np.mean(value))
        valid[2:4] = True
        del invalid["X11"]
        del invalid["X12"]

    if not evidence.geometry_reliable:
        invalid.update(dict.fromkeys(_CANOPY_IDS[4:], "unreliable_canopy_geometry"))
    elif evidence.clipped:
        invalid.update(dict.fromkeys(_CANOPY_IDS[4:], "canopy_geometry_clipped"))
    elif not foliage_area:
        invalid.update(dict.fromkeys(_CANOPY_IDS[4:], "empty_foliage_mask"))
    else:
        _measure_geometry(foliage_mask, values, valid, invalid, diagnostics)

    return values, valid, diagnostics


def _measure_geometry(
    mask: BinaryMask,
    values: NDArray[np.float64],
    valid: NDArray[np.bool_],
    invalid: dict[str, str],
    diagnostics: dict[str, object],
) -> None:
    ys, xs = np.nonzero(mask)
    top, bottom = int(ys.min()), int(ys.max())
    left, right = int(xs.min()), int(xs.max())
    height, width = bottom - top + 1, right - left + 1
    if height < 2 or width < 2:
        invalid.update(dict.fromkeys(_CANOPY_IDS[4:], "degenerate_canopy_geometry"))
        diagnostics["canopy_bbox_xywh"] = (left, top, width, height)
        return
    solidity = _solidity(mask)
    if solidity is None:
        invalid["X13"] = "degenerate_convex_hull"
    else:
        values[4] = solidity
        valid[4] = True
        del invalid["X13"]
    if width > 0:
        values[5] = height / width
        valid[5] = True
        del invalid["X14"]

    circularity, perimeter = _circularity(mask)
    diagnostics["contour_perimeter_px"] = perimeter
    if circularity is not None:
        values[6] = circularity
        valid[6] = True
        del invalid["X15"]
    else:
        invalid["X15"] = "degenerate_contour"

    row_spans = np.zeros(mask.shape[0], dtype=np.intp)
    for row in np.flatnonzero(mask.any(axis=1)):
        occupied_columns = np.flatnonzero(mask[row])
        row_spans[row] = occupied_columns[-1] - occupied_columns[0] + 1
    widest_row = int(np.flatnonzero(row_spans == row_spans.max())[0])
    values[7] = (widest_row - top) / height
    valid[7] = True
    del invalid["X16"]
    diagnostics.update(
        {
            "canopy_bbox_xywh": (left, top, width, height),
            "widest_row_y": widest_row,
        }
    )


def _solidity(mask: BinaryMask) -> float | None:
    points = np.column_stack(np.nonzero(mask)[::-1]).astype(np.int32)
    hull = cv2.convexHull(points)
    if cv2.contourArea(hull) <= 0.0:
        return None
    hull_mask = np.zeros(mask.shape, dtype=np.uint8)
    cv2.fillConvexPoly(hull_mask, hull, 1)
    hull_area = int(np.count_nonzero(hull_mask))
    return float(np.count_nonzero(mask) / hull_area)


def _circularity(mask: BinaryMask) -> tuple[float | None, float]:
    contours, hierarchy = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_TREE, cv2.CHAIN_APPROX_NONE
    )
    if not contours or hierarchy is None:
        return None, 0.0
    net_area = 0.0
    perimeter = 0.0
    for contour, relation in zip(contours, hierarchy[0], strict=True):
        depth = 0
        parent = int(relation[3])
        while parent >= 0:
            depth += 1
            parent = int(hierarchy[0][parent][3])
        contour_area = float(cv2.contourArea(contour))
        net_area += contour_area if depth % 2 == 0 else -contour_area
        perimeter += float(cv2.arcLength(contour, True))
    if net_area <= 0.0 or perimeter <= 0.0:
        return None, perimeter
    return 4.0 * pi * net_area / (perimeter * perimeter), perimeter


def _is_bool_mask(mask: object) -> bool:
    return isinstance(mask, np.ndarray) and mask.ndim == 2 and mask.dtype == np.bool_
