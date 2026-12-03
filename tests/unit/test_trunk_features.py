"""Independent Report 1 §2.1 fixtures for the mask-to-feature path."""

from dataclasses import replace
from math import atan, degrees, sqrt

import cv2
import numpy as np
import pytest

from tree_cbir.config import FEATURE_IDS, TRUNK
from tree_cbir.features import trunk
from tree_cbir.features.trunk import (
    LAB_BARK_PROFILE,
    TrunkFeatureEvidence,
    extract_trunk_features,
    measure_trunk_features,
)

TRUSTED = TrunkFeatureEvidence(
    mask_reliable=True,
    height_reliable=True,
    base_reliable=True,
    bark_reliable=True,
    width_reliable=True,
    centerline_reliable=True,
    topology_reliable=True,
)


def measure(mask, *, rgb=None, evidence=TRUSTED, expected_height=None, bark_profile=None):
    return measure_trunk_features(
        rgb, mask, evidence=evidence, expected_height_px=expected_height, bark_profile=bark_profile
    )


def assert_feature(result, index, expected, is_valid=True, *, tolerance=1e-9):
    values, valid, diagnostics = result
    assert values.dtype == np.float64
    assert valid.dtype == bool
    assert values.shape == valid.shape == (9,)
    assert np.isfinite(values).all()
    assert values[index] == pytest.approx(expected, abs=tolerance, rel=0)
    assert bool(valid[index]) is is_valid
    assert (FEATURE_IDS[TRUNK][index] in diagnostics["invalid_features"]) is not is_valid


def make_centerline(points, *, shape=(8, 10)):
    mask = np.zeros(shape, dtype=bool)
    for y, x in points:
        mask[y, x] = True
    return mask


@pytest.mark.parametrize(("observed_height", "expected"), [(30, 0.6), (75, 1.5)])
def test_x0_uses_inclusive_height_and_keeps_above_one(observed_height, expected):
    mask = np.zeros((80, 10), dtype=bool)
    mask[2 : 2 + observed_height, 3] = True
    result = measure(mask, expected_height=50)
    assert_feature(result, 0, expected)
    assert result[2]["observed_height_px"] == observed_height
    assert result[2]["expected_height_px"] == 50
    assert result[2].get("height_ratio_above_one", False) == (expected > 1)


@pytest.mark.parametrize("expected_height", [None, 0, -2, np.nan, np.inf, -np.inf, 5e-324])
def test_invalid_expected_height_does_not_invalidate_independent_features(expected_height):
    mask = make_centerline([(2, 3), (3, 3), (4, 3), (5, 3)])
    rgb = np.zeros((8, 10, 3), dtype=np.uint8)
    result = measure(mask, rgb=rgb, expected_height=expected_height, bark_profile=LAB_BARK_PROFILE)
    assert_feature(result, 0, 0, False)
    np.testing.assert_array_equal(result[1][1:], True)
    assert result[2]["invalid_features"]["X0"] in {
        "missing_expected_height",
        "invalid_expected_height",
        "nonfinite_height_ratio",
    }


def test_confirmed_absence_is_valid_zero_only_with_trust_and_estimate():
    mask = np.zeros((8, 10), dtype=bool)
    absence = replace(TRUSTED, confirmed_absent=True, height_reliable=False)
    result = measure(mask, evidence=absence, expected_height=50)
    assert_feature(result, 0, 0)
    np.testing.assert_array_equal(result[1][1:], False)
    assert_feature(measure(mask, evidence=absence), 0, 0, False)
    assert_feature(
        measure(mask, evidence=replace(absence, mask_reliable=False), expected_height=50),
        0,
        0,
        False,
    )
    unknown = measure(mask, expected_height=50)
    assert_feature(unknown, 0, 0, False)
    assert unknown[2]["invalid_features"]["X0"] == "unknown_empty_mask"
    mask[3, 4] = True
    contradiction = measure(mask, evidence=absence, expected_height=50)
    assert not contradiction[1].any()
    assert contradiction[2]["invalid_features"]["X0"] == "inconsistent_absence"


@pytest.mark.parametrize(
    "mask",
    [
        None,
        np.ones(4, dtype=bool),
        np.ones((8, 10), dtype=np.uint8),
        np.full((8, 10), np.nan),
        np.full((8, 10), np.inf),
        np.zeros((8, 0), dtype=bool),
        np.ones((9, 10), dtype=bool),
    ],
)
def test_malformed_mask_returns_finite_invalid_features(mask):
    result = measure(mask, rgb=np.zeros((8, 10, 3), dtype=np.uint8), expected_height=50)
    np.testing.assert_array_equal(result[0], 0)
    np.testing.assert_array_equal(result[1], False)
    assert tuple(result[2]["invalid_features"]) == FEATURE_IDS[TRUNK]


def test_unreliable_or_unverified_mask_prevents_measurement():
    mask = make_centerline([(2, 3), (3, 3), (4, 3)])
    for evidence in (TrunkFeatureEvidence(), replace(TRUSTED, mask_reliable=False)):
        result = measure(mask, evidence=evidence, expected_height=50)
        assert not result[1].any()
        assert set(result[2]["invalid_features"].values()) == {"unreliable_mask"}


def test_x1_x3_median_of_in_mask_lab_channels(monkeypatch):
    mask = make_centerline([(2, 3), (3, 3), (4, 3)])
    rgb = np.full((8, 10, 3), 255, dtype=np.uint8)
    rgb[mask] = [[0, 10, 20], [30, 40, 50], [60, 70, 80]]

    def supplied_lab(pixels, conversion):
        assert conversion == cv2.COLOR_RGB2Lab
        assert pixels.dtype == np.float32
        np.testing.assert_allclose(
            pixels[:, 0, :] * 255,
            [[0, 10, 20], [30, 40, 50], [60, 70, 80]],
            atol=1e-5,
            rtol=0,
        )
        return np.array([[[20, 8, -3]], [[40, 0, 11]], [[80, -5, 5]]], dtype=np.float32)

    monkeypatch.setattr(trunk.cv2, "cvtColor", supplied_lab)
    result = measure(mask, rgb=rgb, bark_profile=LAB_BARK_PROFILE)
    for index, expected in enumerate((40, 0, 5), start=1):
        assert_feature(result, index, expected)
    assert result[2]["bark_profile"] == LAB_BARK_PROFILE


@pytest.mark.parametrize(
    ("swatch", "d65_lab", "tolerance"),
    [
        ((0, 0, 0), (0, 0, 0), 1e-9),
        ((255, 255, 255), (100, 0, 0), 1e-9),
        ((0, 255, 0), (87.735, -86.183, 83.179), 0.05),
        ((0, 0, 255), (32.297, 79.188, -107.860), 0.05),
    ],
)
def test_lab_units_and_signed_chroma(swatch, d65_lab, tolerance):
    # D65 reference values for black, white, and full sRGB primaries.
    mask = make_centerline([(2, 3), (3, 3), (4, 3)])
    rgb = np.full((8, 10, 3), (255, 0, 0), dtype=np.uint8)
    rgb[mask] = swatch
    result = measure(mask, rgb=rgb, bark_profile=LAB_BARK_PROFILE)
    for index, expected in enumerate(d65_lab, start=1):
        assert_feature(result, index, expected, tolerance=tolerance)
    lightness, green_red, blue_yellow = result[0][1:4]
    assert 0 <= lightness <= 100
    assert -128 <= green_red <= 127
    assert -128 <= blue_yellow <= 127


def test_bark_needs_reliable_pixels_rgb_and_explicit_profile():
    mask = make_centerline([(2, 3), (3, 3), (4, 3)])
    rgb = np.zeros((8, 10, 3), dtype=np.uint8)
    for result in (
        measure(mask, rgb=rgb),
        measure(mask, rgb=rgb, bark_profile="unrecognized"),
        measure(mask, bark_profile=LAB_BARK_PROFILE),
        measure(mask, rgb=rgb.astype(float), bark_profile=LAB_BARK_PROFILE),
        measure(mask, rgb=rgb[..., 0], bark_profile=LAB_BARK_PROFILE),
        measure(
            mask,
            rgb=rgb,
            evidence=replace(TRUSTED, bark_reliable=False),
            bark_profile=LAB_BARK_PROFILE,
        ),
    ):
        np.testing.assert_array_equal(result[1][1:4], False)
        assert_feature(result, 4, 0)
    empty = measure(
        np.zeros_like(mask),
        rgb=rgb,
        evidence=replace(TRUSTED, confirmed_absent=True),
        expected_height=50,
        bark_profile=LAB_BARK_PROFILE,
    )
    np.testing.assert_array_equal(empty[1][1:4], False)


def test_x4_measures_outer_coordinate_span_including_between_disconnected_runs():
    mask = np.zeros((8, 10), dtype=bool)
    mask[1, 2:5] = True
    mask[2, [2, 6]] = True
    mask[3, 1:10] = True
    result = measure(mask)
    assert_feature(result, 4, 0.4)
    assert result[2]["median_width_px"] == 4
    one_column = make_centerline([(1, 3), (2, 3), (3, 3)])
    assert_feature(measure(one_column), 4, 0)


def test_x4_uses_all_supported_rows_beyond_the_first_twenty():
    mask = np.zeros((45, 10), dtype=bool)
    mask[1:22, 2:5] = True
    mask[22:44, 1:10] = True
    assert_feature(measure(mask), 4, 0.8)
    support = np.arange(45) < 22
    assert_feature(measure(mask, evidence=replace(TRUSTED, supported_rows=support)), 4, 0.2)
    assert_feature(
        measure(mask, evidence=replace(TRUSTED, supported_rows=np.zeros(45, dtype=bool))),
        4,
        0,
        False,
    )


@pytest.mark.parametrize("support", [np.ones((8, 1), dtype=bool), np.ones(8), np.ones(9, bool)])
def test_invalid_row_metadata_does_not_remove_height_or_topology(support):
    mask = make_centerline([(2, 3), (3, 3), (4, 3)])
    result = measure(mask, expected_height=5, evidence=replace(TRUSTED, supported_rows=support))
    assert_feature(result, 0, 0.6)
    assert_feature(result, 8, 0)
    np.testing.assert_array_equal(result[1][4:8], False)


@pytest.mark.parametrize(
    ("points", "angle", "curvature"),
    [
        ([(0, 2), (1, 3), (2, 4)], 45, 0),
        ([(0, 4), (1, 3), (2, 2)], 45, 0),
        ([(0, 2), (1, 2), (2, 2)], 0, 0),
        ([(0, 0), (1, 3), (2, 0)], 0, sqrt(2) / 3),
        ([(0, 2), (2, 3), (4, 4)], degrees(atan(0.5)), 0),
    ],
)
def test_x5_x6_ols_with_straight_mirrored_curved_and_interrupted_masks(points, angle, curvature):
    result = measure(make_centerline(points))
    assert_feature(result, 5, angle)
    assert_feature(result, 6, curvature)


def test_x5_x6_minimum_distinct_rows():
    two_rows = measure(make_centerline([(1, 2), (3, 4)]))
    assert_feature(two_rows, 5, 45)
    assert_feature(two_rows, 6, 0, False)
    one_row = measure(make_centerline([(1, 2), (1, 4)]))
    assert_feature(one_row, 5, 0, False)
    assert_feature(one_row, 6, 0, False)


def test_clipped_or_occluded_extents_gate_only_dependent_measurements():
    mask = np.zeros((8, 10), dtype=bool)
    mask[1:8, 3:6] = True
    mask[3:5] = False
    result = measure(
        mask,
        evidence=replace(
            TRUSTED, height_reliable=False, base_reliable=False, topology_reliable=False
        ),
        expected_height=8,
    )
    for index in (0, 6, 7, 8):
        assert_feature(result, index, 0, False)
    assert_feature(result, 4, 0.2)
    assert_feature(result, 5, 0)
    horizontal_mask = np.roll(mask, -3, axis=1)
    horizontal_clip = measure(
        horizontal_mask,
        evidence=replace(TRUSTED, width_reliable=False, centerline_reliable=False),
        expected_height=8,
    )
    assert_feature(horizontal_clip, 0, 0.875)
    for index in (4, 5, 6):
        assert_feature(horizontal_clip, index, 0, False)
    assert_feature(horizontal_clip, 7, 1)


def test_x7_closed_basal_band_preserves_fractional_median_and_skips_unknown_rows():
    mask = np.zeros((102, 15), dtype=bool)
    for y in (1, 20, 39, 86, 100):
        mask[y, [1, 4, 7, 10]] = True
    mask[40, 3:7] = True
    mask[85, [2, 9]] = True
    mask[50, [1, 4, 7, 10, 13]] = True
    support = np.ones(102, dtype=bool)
    support[50] = False
    evidence = replace(TRUSTED, supported_rows=support)
    assert_feature(measure(mask, evidence=evidence), 7, 1.5, tolerance=0)
    mask[[20, 39, 86], :] = False
    assert_feature(measure(mask, evidence=evidence), 7, 1.5, tolerance=0)
    support[[40, 85]] = False
    assert_feature(measure(mask, evidence=evidence), 7, 0, False, tolerance=0)


@pytest.mark.parametrize("stem_columns", [(3,), (3, 7)])
def test_x7_single_and_two_separate_stems(stem_columns):
    mask = np.zeros((14, 11), dtype=bool)
    mask[1:13, stem_columns] = True
    assert_feature(measure(mask), 7, len(stem_columns), tolerance=0)


def test_x8_merges_adjacent_nodes_counts_two_lower_clusters_and_excludes_upper(monkeypatch):
    skeleton = np.zeros((20, 20), dtype=bool)
    skeleton[1:18, 9] = True
    skeleton[3, 5:10] = True  # One upper junction.
    skeleton[11, 5:10] = True  # Lower adjacent degree-three pair.
    skeleton[12, 9:14] = True
    skeleton[17, 6:14] = True  # Second lower T junction.

    def supplied_skeleton(mask):
        np.testing.assert_array_equal(mask, skeleton)
        return skeleton.copy()

    monkeypatch.setattr(trunk, "skeleton", supplied_skeleton)
    assert_feature(measure(skeleton), 8, 2, tolerance=0)
    uncertain = measure(skeleton, evidence=replace(TRUSTED, topology_reliable=False))
    assert_feature(uncertain, 8, 0, False, tolerance=0)
    assert_feature(uncertain, 7, 1)


def test_x8_uses_whole_graph_and_tests_cluster_centroid_at_half_boundary(monkeypatch):
    skeleton = np.zeros((14, 15), dtype=bool)
    skeleton[1:13, 7] = True  # Midpoint y = 6.5.
    skeleton[6, 3:8] = True
    skeleton[7, 7:12] = True  # Cluster rows 6 and 7 -> centroid 6.5.
    monkeypatch.setattr(trunk, "skeleton", lambda mask: mask)
    assert_feature(measure(skeleton), 8, 1, tolerance=0)
    skeleton[7, 8:12] = False
    assert_feature(measure(skeleton), 8, 0, tolerance=0)


def test_x8_real_thinning_and_corner_adjacency():
    straight = np.zeros((25, 22), dtype=bool)
    straight[2:22, 6:9] = True
    assert_feature(measure(straight), 8, 0, tolerance=0)
    thick_t = straight.copy()
    thick_t[16:19, 7:18] = True
    assert_feature(measure(thick_t), 8, 1, tolerance=0)

    # A pure diagonal arm must connect, while an orthogonal elbow creates no junction.
    skeleton = make_centerline([(2, 5), (3, 5), (4, 5), (5, 5), (6, 4), (6, 6), (7, 3), (7, 7)])
    assert trunk._lower_junction_count(skeleton, twice_midpoint_y=9) == 1
    elbow = make_centerline([(1, 3), (2, 3), (3, 3), (3, 4), (3, 5)])
    assert trunk._lower_junction_count(elbow, twice_midpoint_y=4) == 0


def test_shared_synthetic_scene_preserves_feature_order_and_grid(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    mask = scene.trunk.result.masks["trunk"]
    result = measure(
        mask,
        rgb=scene.rgb,
        expected_height=scene.trunk.geometry.expected_height.value,
        bark_profile=LAB_BARK_PROFILE,
    )
    assert FEATURE_IDS[TRUNK] == tuple(f"X{i}" for i in range(9))
    for index, expected in [(0, 0.925), (4, 23 / 768), (5, 0), (6, 0), (7, 1), (8, 0)]:
        assert_feature(result, index, expected)
    assert result[1].all()


def test_legacy_positional_entry_point_retains_hsv_and_historical_width():
    mask = make_centerline([(2, 3), (3, 3), (4, 3)])
    rgb = np.full((8, 10, 3), (255, 0, 0), dtype=np.uint8)
    values, valid, diagnostics = extract_trunk_features(rgb, mask, 5)
    np.testing.assert_array_equal(values[1:4], [0, 255, 255])
    assert values[4] == 0.1
    assert valid.all()
    assert diagnostics == {"semantic": "partial"}
