"""Experimental center-seeded foreground summary for model selection only."""

from threading import Lock

import cv2
import numpy as np

_GRABCUT_LOCK = Lock()


def foreground_profile(rgb):
    small = cv2.resize(rgb, (96, 128), interpolation=cv2.INTER_AREA)
    y, x = np.ogrid[:128, :96]
    ellipse = ((x - 47.5) / 30) ** 2 + ((y - 61.5) / 58) ** 2 <= 1
    labels = np.where(ellipse, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    labels[:2] = labels[-2:] = cv2.GC_BGD
    labels[:, :2] = labels[:, -2:] = cv2.GC_BGD
    with _GRABCUT_LOCK:
        cv2.setRNGSeed(1729)
        cv2.grabCut(
            small, labels, None, np.zeros((1, 65)), np.zeros((1, 65)), 2, cv2.GC_INIT_WITH_MASK
        )
    mask = (labels & 1).astype(np.uint8)
    _, components, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if len(stats) > 1:
        mask = components == 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())
    coverage = mask.mean()
    supported = 0.04 <= coverage <= 0.79 and mask[28:104, 29:67].mean() >= 0.23
    if not supported:
        return None
    ys, xs = np.nonzero(mask)
    cut = mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    grid = cv2.resize(cut.astype(np.float32), (8, 8), interpolation=cv2.INTER_AREA)
    # Preserve the cross-image silhouette aspect ratio alongside a normalized
    # occupancy grid. The shaping operation adds no component-specific labels.
    return np.r_[grid.ravel(), cut.shape[1] / (cut.shape[0] + cut.shape[1]), coverage]
