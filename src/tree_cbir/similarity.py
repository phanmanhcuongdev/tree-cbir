"""Exact Top-5 over normalized records using the experimental A22/A23 policy."""

import json
from dataclasses import dataclass
from hashlib import sha256
from math import fsum, isclose

import numpy as np

from .config import FEATURE_DIMENSION, FEATURE_GROUP_SLICES


@dataclass(frozen=True)
class Record:
    image_id: str
    normalized: np.ndarray
    valid: np.ndarray
    extractor_id: str
    fit_id: str

    def __post_init__(self):
        z, valid = self.normalized, self.valid
        if not all((self.image_id, self.extractor_id, self.fit_id)):
            raise ValueError("missing record identity")
        if z.shape != (FEATURE_DIMENSION,) or valid.shape != z.shape or valid.dtype != bool:
            raise ValueError("expected 38 coordinates and boolean validity")
        if not np.isfinite(z).all() or np.any((z[valid] < 0) | (z[valid] > 1)):
            raise ValueError("normalized coordinates outside bounded profile")


@dataclass(frozen=True)
class RankingProfile:
    profile_id: str
    extractor_id: str
    fit_id: str
    active: np.ndarray
    weights: tuple[float, ...]
    min_query_coverage: float
    min_pair_coverage: float

    def __post_init__(self):
        if not all((self.profile_id, self.extractor_id, self.fit_id)):
            raise ValueError("missing profile identity")
        if self.active.shape != (38,) or self.active.dtype != bool:
            raise ValueError("invalid active dimensions")
        if (
            len(self.weights) != 5
            or not all(0 <= w <= 1 for w in self.weights)
            or not isclose(fsum(self.weights), 1, rel_tol=0, abs_tol=1e-12)
        ):
            raise ValueError("expected five nonnegative weights summing to one")
        for w, sl in zip(self.weights, FEATURE_GROUP_SLICES.values(), strict=True):
            if w and not self.active[sl].any():
                raise ValueError("positive weight on inactive group")
        if min(self.weights[:2]) <= 0 or not all(
            0 <= t <= 1 for t in (self.min_query_coverage, self.min_pair_coverage)
        ):
            raise ValueError("invalid morphology weights or coverage")


def ranking_profile_data(profile: RankingProfile) -> dict:
    """Serialize the scoring policy, not an approval or a normalization fit."""
    return {
        "schema": "task-c-ranking-v1",
        "metric": "bounded-mae-with-unit-missing-cost-v1",
        "profile_id": profile.profile_id,
        "extractor_id": profile.extractor_id,
        "fit_id": profile.fit_id,
        "active": profile.active.tolist(),
        "weights": list(profile.weights),
        "min_query_coverage": profile.min_query_coverage,
        "min_pair_coverage": profile.min_pair_coverage,
    }


def ranking_profile_from_data(data: dict) -> RankingProfile:
    if not isinstance(data, dict):
        raise ValueError("ranking configuration must be an object")
    if data.get("schema") != "task-c-ranking-v1" or data.get("metric") != (
        "bounded-mae-with-unit-missing-cost-v1"
    ):
        raise ValueError("unsupported ranking schema or metric")
    active = data.get("active")
    if (
        not isinstance(active, list)
        or len(active) != 38
        or any(type(v) is not bool for v in active)
    ):
        raise ValueError("active must contain exactly 38 JSON booleans")
    for key in ("profile_id", "extractor_id", "fit_id"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ValueError("missing ranking identity")
    try:
        return RankingProfile(
            data["profile_id"],
            data["extractor_id"],
            data["fit_id"],
            np.array(active, dtype=bool),
            tuple(data["weights"]),
            data["min_query_coverage"],
            data["min_pair_coverage"],
        )
    except (KeyError, TypeError) as error:
        raise ValueError("incomplete ranking configuration") from error


def ranking_profile_digest(profile: RankingProfile) -> str:
    payload = json.dumps(
        ranking_profile_data(profile), sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class GroupScore:
    group: str
    active: int
    shared: int
    measured: float | None
    effective: float | None
    weight: float
    contribution: float


@dataclass(frozen=True)
class Match:
    image_id: str
    score: float
    coverage: float
    groups: tuple[GroupScore, ...]


@dataclass(frozen=True)
class SearchResult:
    status: str
    matches: tuple[Match, ...]
    eligible_count: int
    rejected: dict[str, str]


def rank(query: Record, gallery, profile: RankingProfile) -> SearchResult:
    def check(record):
        if (record.extractor_id, record.fit_id) != (profile.extractor_id, profile.fit_id):
            raise ValueError("incompatible extractor or fit")

    def compare(candidate):
        groups = []
        for (group, sl), weight in zip(FEATURE_GROUP_SLICES.items(), profile.weights, strict=True):
            active = profile.active[sl]
            shared = active & query.valid[sl] & candidate.valid[sl]
            n, k = int(active.sum()), int(shared.sum())
            difference = float(
                np.abs(query.normalized[sl][shared] - candidate.normalized[sl][shared]).sum()
            )
            effective = (difference + (n - k)) / n if n else None
            groups.append(
                GroupScore(
                    group.value,
                    n,
                    k,
                    difference / k if k else None,
                    effective,
                    weight,
                    weight * (effective or 0.0),
                )
            )
        coverage = fsum(g.weight * g.shared / g.active for g in groups if g.active)
        morphology = any(g.weight and g.shared for g in groups[:2])
        score = max(0.0, 1 - fsum(g.contribution for g in groups))
        return Match(candidate.image_id, score, coverage, tuple(groups)), morphology

    check(query)
    own, morphology = compare(query)
    if not morphology or own.coverage < profile.min_query_coverage:
        return SearchResult("insufficient_query", (), 0, {})
    matches = []
    rejected = {}
    seen = set()
    for item in gallery:
        check(item)
        if item.image_id in seen:
            raise ValueError("duplicate gallery ID")
        seen.add(item.image_id)
        match, morphology = compare(item)
        if not morphology:
            rejected[item.image_id] = "no_shared_trunk_or_canopy"
        elif match.coverage < profile.min_pair_coverage:
            rejected[item.image_id] = "insufficient_pair_coverage"
        else:
            matches.append(match)
    matches.sort(key=lambda m: (-m.score, m.image_id))
    status = "ok" if len(matches) >= 5 else "insufficient_candidates"
    return SearchResult(status, tuple(matches[:5]), len(matches), rejected)
