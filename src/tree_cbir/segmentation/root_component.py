"""Fixture/development registration for C's unvalidated RGB root candidate."""

import json
from dataclasses import asdict, replace
from hashlib import sha256
from importlib.metadata import version

from ..config import FeatureGroup
from ..extractor import ComponentInputs, ComponentRegistration
from ..features.root import RootMeasurementConfig, measure_root_features
from ..models import AlgorithmVersion, ExtractionProfileKind, RGBImage
from ..utils.color import rgb_to_gray
from ..utils.edges import canny
from .root_candidate import RootCandidateConfig, segment_root_candidate
from .root_fallback import EstimatedRootConfig
from .root_search import RobustRootSearchConfig


def make_root_registration(
    candidate: RootCandidateConfig,
    measurement: RootMeasurementConfig,
    *,
    canny_low: int,
    canny_high: int,
    estimated_fallback: EstimatedRootConfig | None = None,
    robust_search: RobustRootSearchConfig | None = None,
) -> ComponentRegistration:
    """Pin segmentation, math, edge settings and runtime dependencies together.

    The returned callback is fixture-only until real-image quality and production
    settings are accepted. A production registry rejects its kind automatically.
    No root observation is promoted merely because a candidate mask is nonempty.
    """
    if not 0 <= canny_low < canny_high:
        raise ValueError("invalid Canny thresholds")
    if robust_search is not None and estimated_fallback is None:
        raise ValueError("robust search requires explicit estimated-fallback configuration")
    payload = {
        "diagnostic_schema": "distinct-missing-and-unreliable-trunk-v2",
        "candidate": asdict(candidate),
        "measurement": asdict(measurement),
        "canny": [canny_low, canny_high],
        "dependencies": {
            name: version(name)
            for name in ("numpy", "opencv-python-headless", "scipy", "scikit-image", "networkx")
        },
    }
    if estimated_fallback is not None:
        payload["estimated_fallback"] = asdict(estimated_fallback)
    if robust_search is not None:
        payload["robust_search"] = asdict(robust_search)
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    revision = "5" if robust_search is not None else "3" if estimated_fallback else "2"
    pin = AlgorithmVersion("experimental-root-component", revision, digest)

    def operation(rgb: RGBImage, inputs: ComponentInputs):
        observation = segment_root_candidate(
            rgb,
            inputs.trunk,
            candidate,
            estimated_fallback=estimated_fallback,
            robust_search=robust_search,
        )
        observation = replace(observation, state=replace(observation.state, version=pin))
        return measure_root_features(
            observation, inputs.trunk, canny(rgb_to_gray(rgb), canny_low, canny_high), measurement
        )

    return ComponentRegistration(FeatureGroup.ROOT, pin, ExtractionProfileKind.FIXTURE, operation)
