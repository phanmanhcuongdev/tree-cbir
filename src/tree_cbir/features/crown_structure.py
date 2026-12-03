"""Explainable image descriptors with no required part masks."""

from dataclasses import dataclass
from time import perf_counter

import cv2
import numpy as np

from ..component_contracts import validate_image

SCHEMA = "spatial-gradient-108-v1"
EXTRACTOR = f"crown-structure-extractor-v1:opencv-{cv2.__version__}"
NORMALIZATION = "natural-bounds-histogram-l1-v1"
RANKING = "spatial-gradient-tv80-edge20-v1"
GROUPS = {"gradient": slice(0, 108), "profile": slice(108, 172), "appearance": slice(172, 252)}
DIMENSIONS = 108
FEATURE_NAMES = tuple(
    f"r{row + 1}c{col + 1}.{stat}"
    for row in range(4)
    for col in range(3)
    for stat in (*[f"orientation_{i}" for i in range(8)], "edge_energy")
)


@dataclass(frozen=True)
class CrownFeatures:
    vector: np.ndarray
    usable: bool
    diagnostics: dict


def _distribution(weights):
    total = weights.sum()
    return weights / total if total > 0 else np.zeros_like(weights)


def _gradient(rgb, evidence=None):
    validate_image(rgb)
    small = cv2.resize(rgb, (96, 128), interpolation=cv2.INTER_AREA)
    grayscale = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255
    gray = cv2.GaussianBlur(grayscale, (3, 3), 0)
    dx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3, scale=1 / 8)
    dy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3, scale=1 / 8)
    magnitude = np.hypot(dx, dy)
    angle = (np.arctan2(dy, dx) % np.pi) * (8 / np.pi)
    started = perf_counter()
    contrast_scale = max(float(np.percentile(magnitude, 90)), 0.006)
    center = np.exp(-0.5 * ((np.arange(96) - 47.5) / 33) ** 2)
    center = np.broadcast_to(center, (128, 96))
    normalized_edge = np.minimum(magnitude / contrast_scale, 1)
    normalization_seconds = perf_counter() - started

    gradient = []
    raw_cells = []
    for y in range(0, 128, 32):
        for x in range(0, 96, 32):
            area = np.s_[y : y + 32, x : x + 32]
            orientation = angle[area].ravel()
            low = orientation.astype(np.int32)
            fraction = orientation - low
            votes = (normalized_edge[area] * center[area]).ravel()
            hist = np.bincount(low % 8, votes * (1 - fraction), minlength=8)
            hist += np.bincount((low + 1) % 8, votes * fraction, minlength=8)
            started = perf_counter()
            gradient.extend(_distribution(hist))
            energy = float(votes.mean())
            gradient.append(energy)
            normalization_seconds += perf_counter() - started
            if evidence is not None:
                raw_cells.extend([*hist, energy])

    intensity_range = float(np.ptp(np.percentile(gray, [5, 95])))
    edge_support = float((magnitude[:, 16:80] > 0.018).mean())
    usable = intensity_range >= 0.055 and edge_support >= 0.006
    result = CrownFeatures(
        np.clip(np.asarray(gradient), 0, 1),
        usable,
        {
            "intensity_p95_minus_p05": intensity_range,
            "central_gradient_fraction": edge_support,
        },
    )
    if evidence is not None:
        evidence.update(
            resized=small,
            grayscale=grayscale,
            smoothed=gray,
            magnitude=magnitude,
            orientation_bins=angle,
            normalized_edge=normalized_edge,
            contrast_scale=contrast_scale,
            raw=raw_cells,
            normalization_seconds=normalization_seconds,
        )
    return result, small, center


def extract_structure(rgb, *, evidence=None):
    """Return the selected 108-dimensional production representation."""
    return _gradient(rgb, evidence)[0]


def extract_crown(rgb):
    """Extract the development-only 252-position candidate union."""
    gradient, small, center = _gradient(rgb)
    lab = cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_RGB2Lab)
    profiles = []
    for y in range(0, 128, 16):
        band = lab[y : y + 16]
        margin = np.stack(
            [np.median(band[:, :12], axis=(0, 1)), np.median(band[:, -12:], axis=(0, 1))]
        )
        delta = np.linalg.norm(band[:, :, None] - margin[None, None, :], axis=3).min(axis=2)
        soft = np.clip((delta - 4) / 28, 0, 1) * center[y : y + 16]
        strips = [float(spatial.mean()) for spatial in np.split(soft, 6, axis=1)]
        profiles.extend(strips)
        profiles.extend((float(soft.mean()), float(np.mean(soft > 0.45))))

    hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
    appearance = []
    for y in range(0, 128, 32):
        pixels = hsv[y : y + 32]
        s = pixels[..., 1].astype(np.float64) / 255
        hue = np.bincount(
            (pixels[..., 0] // 15).ravel(), (s * center[y : y + 32]).ravel(), minlength=12
        )
        appearance.extend(_distribution(hue))
        for channel in (1, 2):
            bins = (pixels[..., channel] // 64).ravel()
            hist = np.bincount(bins, weights=center[y : y + 32].ravel(), minlength=4)
            appearance.extend(_distribution(hist))

    vector = np.clip(np.r_[gradient.vector, profiles, appearance], 0, 1)
    return CrownFeatures(vector, gradient.usable, gradient.diagnostics)


def cell_distances(query, gallery):
    """Return per-cell orientation, energy and combined distances."""
    delta = np.abs(gallery - query).reshape(-1, 12, 9)
    orientation = delta[:, :, :8].sum(axis=2) * 0.5
    energy = delta[:, :, 8]
    return orientation, energy, 0.8 * orientation + 0.2 * energy


def group_distances(query, gallery):
    """Return bounded distances in gradient/profile/appearance order."""
    delta = np.abs(gallery - query)
    _, _, gradient = cell_distances(query[GROUPS["gradient"]], gallery[:, GROUPS["gradient"]])
    grad_distance = gradient.mean(axis=1)
    soft_distance = delta[:, GROUPS["profile"]].mean(axis=1)
    color = delta[:, GROUPS["appearance"]].reshape(-1, 4, 20)
    color_distance = (color.sum(axis=2) / 6).mean(axis=1)
    return np.column_stack((grad_distance, soft_distance, color_distance))
