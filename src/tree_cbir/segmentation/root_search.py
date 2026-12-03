"""Opt-in support-aware search with explicitly configured classical bark affinity."""

from dataclasses import dataclass
from math import isfinite

import cv2
import numpy as np


@dataclass(frozen=True)
class RobustRootSearchConfig:
    component_height_fraction: float = 0.25
    basal_radius_widths: float = 1.0
    luminance_weight: float = 1.0
    palette_bins: int = 1
    closing_size: int = 1
    connection_gap_px: int = 1

    def __post_init__(self):
        for value in (self.component_height_fraction, self.luminance_weight):
            if not isfinite(value) or not 0 < value <= 1:
                raise ValueError("root-search fractions must be finite and in (0, 1]")
        if not isfinite(self.basal_radius_widths) or self.basal_radius_widths <= 0:
            raise ValueError("basal radius must be positive and finite")
        for value in (self.palette_bins, self.closing_size, self.connection_gap_px):
            if type(value) is not int or value < 1:
                raise ValueError("root-search pixel/bin settings must be positive integers")
        if self.closing_size % 2 != 1:
            raise ValueError("root-search closing size must be odd")


def bark_affinity(lab, basal, distance_limit, config: RobustRootSearchConfig):
    """Match deterministic basal color strata with an explicit illumination weight.

    Appearance candidates only; no pixel labels, image identities, external models
    or random initialization are used.
    """
    samples = lab[basal]
    edges = np.quantile(samples[:, 0], np.linspace(0, 1, config.palette_bins + 1))
    centers = []
    for index in range(config.palette_bins):
        selected = samples[(samples[:, 0] >= edges[index]) & (samples[:, 0] <= edges[index + 1])]
        if selected.size:
            centers.append(np.median(selected, axis=0))
    weights = np.array([config.luminance_weight, 1, 1], dtype=np.float32)
    distance = np.full(lab.shape[:2], np.inf)
    for center in centers:
        distance = np.minimum(distance, np.linalg.norm((lab - center) * weights, axis=2))
    return distance <= distance_limit


def close_candidate_gaps(candidate, stem, config: RobustRootSearchConfig):
    """Bridge short color gaps without reintroducing known trunk pixels."""
    kernel = np.ones((config.closing_size, config.closing_size), dtype=np.uint8)
    return (
        cv2.morphologyEx(candidate.astype(np.uint8), cv2.MORPH_CLOSE, kernel).astype(bool) & ~stem
    )
