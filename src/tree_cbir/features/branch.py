"""Visible branch feature math on already observed masks and skeletons."""

from dataclasses import dataclass
from math import hypot, isfinite, sqrt

import numpy as np
from numpy.typing import NDArray

from tree_cbir.config import BRANCH, FEATURE_IDS
from tree_cbir.models import BinaryMask

_BRANCH_IDS = FEATURE_IDS[BRANCH]
_NEIGHBOR_OFFSETS = (
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, -1),
    (0, 1),
    (1, -1),
    (1, 0),
    (1, 1),
)


@dataclass(frozen=True)
class BranchFeatureEvidence:
    """Reliability supplied by the branch observer, not inferred from emptiness."""

    roi_reliable: bool = False
    branch_reliable: bool = False
    confirmed_absent: bool = False
    skeleton_reliable: bool = False
    topology_reliable: bool = False


def measure_branch_features(
    branch_mask: BinaryMask | None,
    roi_mask: BinaryMask | None,
    skeleton_mask: BinaryMask | None,
    *,
    evidence: BranchFeatureEvidence,
    image_diagonal_px: float | None = None,
) -> tuple[NDArray[np.float64], NDArray[np.bool_], dict[str, object]]:
    """Measure X17–X19 using one selected canopy ROI and explicit evidence."""
    values = np.zeros(len(_BRANCH_IDS), dtype=np.float64)
    valid = np.zeros(len(_BRANCH_IDS), dtype=bool)
    invalid = dict.fromkeys(_BRANCH_IDS, "unobserved_branch")
    diagnostics: dict[str, object] = {"invalid_features": invalid}

    if not _is_bool_mask(branch_mask) or not _is_bool_mask(roi_mask):
        invalid.update(dict.fromkeys(_BRANCH_IDS, "invalid_branch_or_roi_mask"))
        return values, valid, diagnostics
    if branch_mask.shape != roi_mask.shape:
        invalid.update(dict.fromkeys(_BRANCH_IDS, "branch_roi_shape_mismatch"))
        return values, valid, diagnostics
    if skeleton_mask is not None and (
        not _is_bool_mask(skeleton_mask) or skeleton_mask.shape != branch_mask.shape
    ):
        invalid.update(dict.fromkeys(_BRANCH_IDS, "invalid_skeleton_mask"))
        return values, valid, diagnostics
    if np.any(branch_mask & ~roi_mask):
        invalid.update(dict.fromkeys(_BRANCH_IDS, "branch_outside_roi"))
        return values, valid, diagnostics
    if skeleton_mask is not None and np.any(skeleton_mask & ~branch_mask):
        invalid.update(dict.fromkeys(_BRANCH_IDS, "skeleton_outside_branch_mask"))
        return values, valid, diagnostics
    if evidence.confirmed_absent and branch_mask.any():
        invalid.update(dict.fromkeys(_BRANCH_IDS, "inconsistent_absence"))
        return values, valid, diagnostics

    roi_area = int(np.count_nonzero(roi_mask))
    branch_area = int(np.count_nonzero(branch_mask))
    if not evidence.roi_reliable or roi_area == 0:
        invalid["X17"] = "unreliable_or_empty_roi"
    elif evidence.branch_reliable or evidence.confirmed_absent:
        values[0] = branch_area / roi_area
        valid[0] = True
        diagnostics["roi_area_px"] = roi_area
        diagnostics["branch_area_px"] = branch_area
        del invalid["X17"]
    else:
        invalid["X17"] = "unreliable_branch_observation"

    if not branch_area:
        invalid["X18"] = invalid["X19"] = "no_visible_branch_skeleton"
        return values, valid, diagnostics
    if skeleton_mask is None or not skeleton_mask.any() or not evidence.skeleton_reliable:
        invalid["X18"] = invalid["X19"] = "unreliable_or_missing_skeleton"
        return values, valid, diagnostics

    adjacency = _skeleton_adjacency(skeleton_mask)
    diagonal = image_diagonal_px
    if diagonal is None:
        diagonal = hypot(branch_mask.shape[1], branch_mask.shape[0])
    if not isfinite(diagonal) or diagonal <= 0:
        invalid["X18"] = "invalid_image_diagonal"
    else:
        length = sum(
            sqrt(2.0) if point[0] != neighbor[0] and point[1] != neighbor[1] else 1.0
            for point, neighbors in adjacency.items()
            for neighbor in neighbors
            if point < neighbor
        )
        values[1] = length / diagonal
        valid[1] = True
        diagnostics["skeleton_length_px"] = length
        del invalid["X18"]

    if evidence.topology_reliable:
        values[2] = _junction_count(adjacency)
        valid[2] = True
        diagnostics["junction_count"] = int(values[2])
        del invalid["X19"]
    else:
        invalid["X19"] = "unreliable_branch_topology"
    return values, valid, diagnostics


def _skeleton_adjacency(mask: BinaryMask) -> dict[tuple[int, int], set[tuple[int, int]]]:
    pixels = set(zip(*np.nonzero(mask), strict=True))
    adjacency: dict[tuple[int, int], set[tuple[int, int]]] = {}
    for y, x in pixels:
        neighbors = set()
        for dy, dx in _NEIGHBOR_OFFSETS:
            neighbor = (y + dy, x + dx)
            if neighbor not in pixels:
                continue
            if dy and dx and ((y + dy, x) in pixels or (y, x + dx) in pixels):
                continue
            neighbors.add(neighbor)
        adjacency[(y, x)] = neighbors
    return adjacency


def _junction_count(adjacency: dict[tuple[int, int], set[tuple[int, int]]]) -> int:
    candidates = {point for point, neighbors in adjacency.items() if len(neighbors) >= 3}
    count = 0
    while candidates:
        cluster = [candidates.pop()]
        for point in cluster:
            adjacent = adjacency[point] & candidates
            cluster.extend(adjacent)
            candidates.difference_update(adjacent)
        count += 1
    return count


def _is_bool_mask(mask: object) -> bool:
    return isinstance(mask, np.ndarray) and mask.ndim == 2 and mask.dtype == np.bool_
