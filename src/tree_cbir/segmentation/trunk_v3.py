"""Experimental V3 inference using only canonical RGB and a fitted local model."""

from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path

import joblib
import numpy as np
from numpy.typing import NDArray
from sklearn.ensemble import RandomForestClassifier

from tree_cbir.component_contracts import validate_image
from tree_cbir.models import BinaryMask, RGBImage

from .region_features import FEATURE_DIMENSION, RegionFeatureMatrix, extract_region_features
from .superpixels import SlicConfig, SuperpixelMap, generate_superpixels

V3_SLIC = SlicConfig("slic_3000_c10", n_segments=3000, compactness=10.0, sigma=0.8)
V3_THRESHOLD = 0.5


@dataclass(frozen=True)
class V3Prediction:
    superpixels: SuperpixelMap
    features: RegionFeatureMatrix
    trunk_probability: NDArray[np.float64]
    mask: BinaryMask


def load_trusted_v3_model(path: Path, *, sha256: str) -> RandomForestClassifier:
    """Load local joblib weights using the SHA-256 from a trusted run manifest."""
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != sha256:
            raise ValueError("V3 model SHA-256 mismatch")
        stream.seek(0)
        model = joblib.load(stream)
    if not isinstance(model, RandomForestClassifier):
        raise ValueError("expected a fitted V3 Random Forest")
    _validate_model(model)
    return model


def _validate_model(model: RandomForestClassifier) -> None:
    if getattr(model, "n_features_in_", None) != FEATURE_DIMENSION or not np.array_equal(
        getattr(model, "classes_", None), [0, 1]
    ):
        raise ValueError("V3 requires the 96 ordered descriptors and fitted classes [0, 1]")


def predict_trunk_v3(rgb: RGBImage, model: RandomForestClassifier) -> V3Prediction:
    """Predict one bool mask using the frozen V3 experiment threshold."""
    validate_image(rgb)
    _validate_model(model)
    regions = generate_superpixels(rgb, V3_SLIC)
    features = extract_region_features(rgb, regions)
    probabilities = model.predict_proba(features.features)[:, 1]
    return V3Prediction(
        regions, features, probabilities, probabilities[regions.labels] >= V3_THRESHOLD
    )
