"""Versioned valid-only Min–Max fit and query normalization for X0–X37."""

import json
from dataclasses import dataclass
from hashlib import sha256

import numpy as np
from numpy.typing import NDArray

from .config import FEATURE_DIMENSION


@dataclass(frozen=True)
class MinMaxFit:
    minimum: NDArray[np.float64]
    maximum: NDArray[np.float64]
    valid_counts: NDArray[np.int64]
    active: NDArray[np.bool_]
    feature_profile_id: str
    fit_manifest_id: str
    clip_out_of_range: bool = True

    def __post_init__(self) -> None:
        arrays = (
            ("minimum", self.minimum, np.float64),
            ("maximum", self.maximum, np.float64),
            ("valid_counts", self.valid_counts, np.int64),
            ("active", self.active, np.bool_),
        )
        for name, array, dtype in arrays:
            if not isinstance(array, np.ndarray) or array.shape != (FEATURE_DIMENSION,):
                raise ValueError(f"{name} must have shape ({FEATURE_DIMENSION},)")
            if array.dtype != dtype:
                raise ValueError(f"{name} must have dtype {np.dtype(dtype)}")
        if not np.isfinite(self.minimum).all() or not np.isfinite(self.maximum).all():
            raise ValueError("fit bounds must be finite")
        if (self.valid_counts < 0).any() or (self.minimum > self.maximum).any():
            raise ValueError("fit counts and bounds are inconsistent")
        expected_active = (self.valid_counts > 0) & (self.minimum < self.maximum)
        if not np.array_equal(self.active, expected_active):
            raise ValueError("active dimensions must have observations and nonconstant bounds")
        if not self.feature_profile_id.strip() or not self.fit_manifest_id.strip():
            raise ValueError("feature profile and fit manifest IDs must be nonempty")
        if not isinstance(self.clip_out_of_range, bool):
            raise ValueError("clip_out_of_range must be bool")

        for name, array, _ in arrays:
            owned = array.copy()
            owned.setflags(write=False)
            object.__setattr__(self, name, owned)

    @property
    def fit_id(self) -> str:
        payload = json.dumps(
            {
                "algorithm": "valid-only-minmax-v1",
                "feature_profile_id": self.feature_profile_id,
                "fit_manifest_id": self.fit_manifest_id,
                "clip_out_of_range": self.clip_out_of_range,
                "minimum": self.minimum.tolist(),
                "maximum": self.maximum.tolist(),
                "valid_counts": self.valid_counts.tolist(),
                "active": self.active.tolist(),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return f"minmax-v1:{sha256(payload.encode('utf-8')).hexdigest()}"


@dataclass(frozen=True)
class NormalizedFeatures:
    values: NDArray[np.float64]
    valid: NDArray[np.bool_]
    below_range: NDArray[np.bool_]
    above_range: NDArray[np.bool_]
    unavailable: NDArray[np.bool_]
    fit_id: str


def fit_minmax(
    values: NDArray[np.float64],
    valid: NDArray[np.bool_],
    *,
    feature_profile_id: str,
    fit_manifest_id: str,
    clip_out_of_range: bool = True,
) -> MinMaxFit:
    """Fit each dimension only from valid indexed observations."""
    data = np.asarray(values)
    observed = np.asarray(valid)
    if data.ndim != 2 or data.shape[1] != FEATURE_DIMENSION or data.shape[0] == 0:
        raise ValueError(f"values must be a nonempty matrix with {FEATURE_DIMENSION} columns")
    if data.dtype.kind not in "fc":
        raise ValueError("values must be floating point")
    if observed.shape != data.shape or observed.dtype != np.bool_:
        raise ValueError("validity must be a bool matrix matching values")
    if not np.isfinite(data[observed]).all():
        raise ValueError("valid observations must be finite")

    minimum = np.zeros(FEATURE_DIMENSION, dtype=np.float64)
    maximum = np.zeros(FEATURE_DIMENSION, dtype=np.float64)
    valid_counts = observed.sum(axis=0, dtype=np.int64)
    for dimension in np.flatnonzero(valid_counts):
        samples = data[observed[:, dimension], dimension]
        minimum[dimension] = samples.min()
        maximum[dimension] = samples.max()
    active = (valid_counts > 0) & (minimum < maximum)
    return MinMaxFit(
        minimum,
        maximum,
        valid_counts,
        active,
        feature_profile_id,
        fit_manifest_id,
        clip_out_of_range,
    )


def normalize_features(
    values: NDArray[np.float64],
    valid: NDArray[np.bool_],
    *,
    fit: MinMaxFit,
    feature_profile_id: str,
) -> NormalizedFeatures:
    """Apply a frozen fit, retaining validity and out-of-range diagnostics."""
    if feature_profile_id != fit.feature_profile_id:
        raise ValueError("feature profile is incompatible with the normalization fit")
    data = np.asarray(values, dtype=np.float64)
    observed = np.asarray(valid)
    if data.ndim not in (1, 2) or data.shape[-1] != FEATURE_DIMENSION:
        raise ValueError(f"values must end in dimension {FEATURE_DIMENSION}")
    if observed.shape != data.shape or observed.dtype != np.bool_:
        raise ValueError("validity must be a bool array matching values")
    if not np.isfinite(data[observed]).all():
        raise ValueError("valid query observations must be finite")

    supported = observed & (fit.valid_counts > 0)
    unavailable = observed & (fit.valid_counts == 0)
    below_range = supported & (data < fit.minimum)
    above_range = supported & (data > fit.maximum)
    normalized = np.zeros(data.shape, dtype=np.float64)

    active = supported & fit.active
    denominator = fit.maximum - fit.minimum
    normalized[active] = (
        data[active] - np.broadcast_to(fit.minimum, data.shape)[active]
    ) / np.broadcast_to(denominator, data.shape)[active]
    if fit.clip_out_of_range:
        np.clip(normalized, 0.0, 1.0, out=normalized)

    return NormalizedFeatures(
        normalized,
        supported,
        below_range,
        above_range,
        unavailable,
        fit.fit_id,
    )
