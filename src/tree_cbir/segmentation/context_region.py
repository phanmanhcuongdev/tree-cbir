"""Explicitly estimated ground search region for development, without human labels."""

from dataclasses import dataclass
from math import floor, isfinite

import numpy as np

from ..component_contracts import validate_image
from ..extractor import ComponentInputs
from ..models import RGBImage
from .context_component import ContextRegionInput
from .root_fallback import EstimatedRootConfig, estimate_visible_base


@dataclass(frozen=True)
class EstimatedGroundConfig:
    above_base_widths: float = 1.0
    fallback_start_fraction: float = 0.75

    def __post_init__(self):
        if not isfinite(self.above_base_widths) or self.above_base_widths < 0:
            raise ValueError("ground margin must be finite and nonnegative")
        if not isfinite(self.fallback_start_fraction) or not 0 < self.fallback_start_fraction < 1:
            raise ValueError("fallback ground boundary must lie inside the image")


def estimated_ground_region(
    rgb: RGBImage,
    inputs: ComponentInputs,
    config: EstimatedGroundConfig,
    root_geometry_config: EstimatedRootConfig,
) -> ContextRegionInput:
    """A visible trunk foot estimates a lower region, but does not certify a horizon."""
    validate_image(rgb)
    stem = inputs.trunk.result.masks.get("trunk") if inputs.trunk is not None else None
    geometry = estimate_visible_base(stem, root_geometry_config) if stem is not None else None
    if geometry is not None:
        boundary = floor(geometry["base"][1] - config.above_base_widths * geometry["width"])
        source = "estimated-visible-trunk-ground-boundary-v1"
    else:
        boundary = floor(rgb.shape[0] * config.fallback_start_fraction)
        source = "estimated-fixed-ground-boundary-fallback-v1"
    boundary = max(1, min(rgb.shape[0] - 1, boundary))
    lower = np.zeros(rgb.shape[:2], dtype=bool)
    lower[boundary:] = True
    return ContextRegionInput(lower, source, False)
