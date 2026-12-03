"""Versioned real-image integration rehearsal, with unchanged quality gates."""

import json
from dataclasses import asdict, replace
from functools import partial
from hashlib import sha256
from importlib.metadata import version

import numpy as np

from ..config import FeatureGroup
from ..extractor import ComponentRegistration, extract_features
from ..features.context import ContextConfig
from ..features.root import RootMeasurementConfig
from ..models import AlgorithmVersion, ExtractionProfile, ExtractionProfileKind
from ..preprocessing import preprocess_image
from ..segmentation.branch import BranchSegmentationConfig, observe_branch
from ..segmentation.canopy import CanopySegmentationConfig, observe_canopy
from ..segmentation.context_component import ContextRegionInput, make_context_registration
from ..segmentation.root_candidate import RootCandidateConfig
from ..segmentation.root_component import make_root_registration
from ..segmentation.trunk_component import HYBRID_TRUNK_VERSION, extract_hybrid_trunk

KIND = ExtractionProfileKind.EXPERIMENTAL
CANOPY = CanopySegmentationConfig()
BRANCH = BranchSegmentationConfig()
ROOT = RootCandidateConfig(4, 1, 4, 5)
ROOT_MEASUREMENT = RootMeasurementConfig(0.25, 1)
CONTEXT = ContextConfig("diagnostic-no-approved-colors-v1", {}, 1, 50, 150, 20)


def _canopy_branch_registration(group, observer, config):
    payload = {
        "producer": "88272b8277e680a7e368aac89beaee5f6f915628",
        "config": asdict(config),
        "dependencies": {
            name: version(name) for name in ("numpy", "opencv-python-headless", "scikit-image")
        },
    }
    digest = sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    pin = AlgorithmVersion(f"classical-{group.value}", "1", digest)
    return ComponentRegistration(group, pin, KIND, partial(observer, version=pin, config=config))


def _context_regions(rgb, _inputs):
    lower = np.zeros(rgb.shape[:2], dtype=bool)
    lower[768:] = True
    return ContextRegionInput(lower, "unvalidated-bottom-quarter-runtime-only", False)


def integration_profile():
    """Use the same RGB-only providers for gallery extraction and uploaded queries."""
    registrations = (
        ComponentRegistration(
            FeatureGroup.TRUNK,
            HYBRID_TRUNK_VERSION,
            KIND,
            lambda rgb, _inputs: extract_hybrid_trunk(rgb),
        ),
        _canopy_branch_registration(FeatureGroup.CANOPY, observe_canopy, CANOPY),
        _canopy_branch_registration(FeatureGroup.BRANCH, observe_branch, BRANCH),
        replace(
            make_root_registration(ROOT, ROOT_MEASUREMENT, canny_low=50, canny_high=150),
            kind=KIND,
        ),
        replace(
            make_context_registration(
                CONTEXT, _context_regions, roi_profile="unvalidated-bottom-quarter-runtime-only-v1"
            ),
            kind=KIND,
        ),
    )
    profile = ExtractionProfile(
        "tree-cbir-real-integration",
        "1",
        KIND,
        {item.group: item.version for item in registrations},
    )
    return profile, registrations


def extract_integration_image(source, *, image_id, profile, registrations):
    image = preprocess_image(source, image_id=image_id)
    return extract_features(
        image.rgb, profile=profile, registrations=registrations, metadata=image.metadata
    )
