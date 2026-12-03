from dataclasses import replace

import numpy as np
import pytest

from tree_cbir.similarity import RankingProfile, Record, rank


def inputs():
    active = np.zeros(38, dtype=bool)
    active[[0, 1, 9, 26]] = True
    p = RankingProfile("fixture", "extract", "fit", active, (0.5, 0.375, 0, 0, 0.125), 0.5, 0.45)
    q = Record("query", np.zeros(38), active.copy(), "extract", "fit")
    return q, p


def test_hand_scored_full_scan_and_trace():
    q, p = inputs()
    gallery = []
    for image_id in "gfedcba":
        z = q.normalized.copy()
        z[[0, 1, 9, 26]] = [0.25, 0.75, 0.5, 1]
        z[10] = 1  # constant or otherwise inactive in the fit
        gallery.append(replace(q, image_id=image_id, normalized=z))
    r = rank(q, gallery, p)
    assert r.eligible_count == 7 and r.status == "ok"
    assert [m.image_id for m in r.matches] == list("abcde")
    assert [m.score for m in r.matches] == [1 - (0.5 * 0.5 + 0.375 * 0.5 + 0.125)] * 5
    v = q.valid.copy()
    v[1] = False
    r = rank(q, [replace(gallery[0], valid=v)], p)
    assert r.matches[0].groups[0].effective == 0.625
    assert r.matches[0].groups[0].measured == 0.25
    assert r.matches[0].coverage == 0.75 and r.status == "insufficient_candidates"
    assert r.matches[0].score < 0.4375


def test_no_overlap_and_morphology():
    q, p = inputs()
    v = q.valid.copy()
    v[:20] = False
    c = replace(q, image_id="bg", valid=v)
    assert rank(c, [q], p).status == "insufficient_query"
    assert rank(q, [c], p).rejected == {"bg": "no_shared_trunk_or_canopy"}
    v[0] = True
    assert rank(q, [c], p).rejected == {"bg": "insufficient_pair_coverage"}
    v[1] = True
    m = rank(q, [c], p).matches[0]
    assert m.groups[1].shared == 0 and m.groups[1].effective == 1


@pytest.mark.parametrize(
    "weights",
    [(0.5, 0.375, 0, 0, 0.25), (0.5, 0.375, -0.1, 0.1, 0.125), (0.5, 0.25, 0.125, 0, 0.125)],
)
def test_invalid_profile_weights(weights):
    _, p = inputs()
    with pytest.raises(ValueError):
        replace(p, weights=weights)


def test_invalid_records_and_empty_gallery():
    q, p = inputs()
    for item in (replace(q, fit_id="other"), replace(q, extractor_id="other")):
        with pytest.raises(ValueError, match="incompatible"):
            rank(q, [item], p)
    with pytest.raises(ValueError, match="duplicate"):
        rank(q, [q, q], p)
    with pytest.raises(ValueError, match="bounded"):
        replace(q, normalized=np.full(38, np.nan))
    assert rank(q, [], p).eligible_count == 0


def test_all_five_groups_match_independent_exhaustive_scalar_reference():
    """Scalar per-coordinate worst-case costs, independent of rank's group trace."""
    from math import fsum

    rng = np.random.default_rng(1234)
    active = np.ones(38, dtype=bool)
    weights = (0.30, 0.30, 0.15, 0.15, 0.10)
    profile = RankingProfile("oracle", "extract", "fit", active, weights, 0.7, 0.6)
    query = Record("query", rng.integers(0, 5, 38) / 4, active.copy(), "extract", "fit")
    gallery = [
        Record(
            f"image-{index:03d}",
            rng.integers(0, 5, 38) / 4,
            rng.random(38) > 0.3,
            "extract",
            "fit",
        )
        for index in range(80)
    ]
    groups = (range(0, 9), range(9, 17), range(17, 20), range(20, 26), range(26, 38))
    expected = []
    for item in gallery:
        if not any(item.valid[:17]):
            continue
        coverage = fsum(
            w * sum(bool(item.valid[k]) for k in indices) / len(indices)
            for w, indices in zip(weights, groups, strict=True)
        )
        if coverage < 0.6:
            continue
        distance = fsum(
            w
            * fsum(
                abs(float(query.normalized[k]) - float(item.normalized[k]))
                if item.valid[k]
                else 1.0
                for k in indices
            )
            / len(indices)
            for w, indices in zip(weights, groups, strict=True)
        )
        expected.append((item.image_id, 1 - distance, coverage))
    expected.sort(key=lambda row: (-row[1], row[0]))
    result = rank(query, reversed(gallery), profile)
    assert result.eligible_count == len(expected)
    assert [row.image_id for row in result.matches] == [row[0] for row in expected[:5]]
    np.testing.assert_allclose(
        [(row.score, row.coverage) for row in result.matches],
        [(row[1], row[2]) for row in expected[:5]],
        rtol=0,
        atol=1e-12,
    )


def test_ranking_serialization_freezes_the_actual_policy():
    from tree_cbir.similarity import (
        ranking_profile_data,
        ranking_profile_digest,
        ranking_profile_from_data,
    )

    query, profile = inputs()
    payload = ranking_profile_data(profile)
    restored = ranking_profile_from_data(payload)
    assert ranking_profile_digest(restored) == ranking_profile_digest(profile)
    assert rank(query, [replace(query, image_id="candidate")], restored) == rank(
        query, [replace(query, image_id="candidate")], profile
    )
    assert ranking_profile_digest(replace(profile, min_pair_coverage=0.5)) != (
        ranking_profile_digest(profile)
    )
    for field, value in (("active", [1] * 38), ("metric", "other"), ("fit_id", "")):
        with pytest.raises(ValueError):
            ranking_profile_from_data({**payload, field: value})
