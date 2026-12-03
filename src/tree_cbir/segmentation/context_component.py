"""Explicit ROI selection and versioned context callback for the M1 handoff."""

import json
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from importlib.metadata import version

from ..component_contracts import ComponentSegmentation
from ..config import FeatureGroup
from ..extractor import ComponentInputs, ComponentRegistration
from ..features.context import ContextConfig, measure_context_features
from ..models import AlgorithmVersion, BinaryMask, ExtractionProfileKind, RGBImage
from .context import observe_context


@dataclass(frozen=True)
class ContextRegionInput:
    lower_roi: BinaryMask
    roi_source: str
    roi_reliable: bool
    independent_exclusions: Mapping[str, Mapping[FeatureGroup, ComponentSegmentation]] = field(
        default_factory=dict
    )
    independent_exclusion_source: str = ""


def make_context_registration(
    config: ContextConfig,
    select_regions: Callable[[RGBImage, ComponentInputs], ContextRegionInput],
    *,
    roi_profile: str,
) -> ComponentRegistration:
    """Use an explicit, versioned ROI provider; never invent a trusted horizon.

    This development registration has FIXTURE kind pending A19/calibration and
    accepted upstream providers. The ROI provider must not use held-out labels
    when this component is eventually qualified for production.
    """
    if not roi_profile.strip() or not callable(select_regions):
        raise ValueError("a callable ROI provider and profile are required")
    # Snapshot predicates so later caller mutations cannot silently change the pin.
    config = replace(config, colors=dict(config.colors))
    payload = {
        "measurement": asdict(config),
        "roi_profile": roi_profile,
        "exclusion_policy": "known-union-and-explicit-regional-evidence-v1",
        "dependencies": {
            name: version(name) for name in ("numpy", "opencv-python-headless", "scikit-image")
        },
    }
    pin = AlgorithmVersion(
        "experimental-context-component",
        "1",
        sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(),
    )

    def operation(rgb: RGBImage, inputs: ComponentInputs):
        regions = select_regions(rgb, inputs)
        observation = observe_context(
            regions.lower_roi,
            {
                group: getattr(inputs, group.value)
                for group in FeatureGroup
                if group != FeatureGroup.CONTEXT
            },
            version=pin,
            roi_source=regions.roi_source,
            roi_reliable=regions.roi_reliable,
            independent_exclusions=regions.independent_exclusions,
            independent_exclusion_source=regions.independent_exclusion_source,
        )
        return measure_context_features(rgb, observation, config)

    return ComponentRegistration(
        FeatureGroup.CONTEXT, pin, ExtractionProfileKind.FIXTURE, operation
    )
