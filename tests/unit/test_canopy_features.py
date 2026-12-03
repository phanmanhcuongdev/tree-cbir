import numpy as np

from tree_cbir.features.canopy import CanopyFeatureEvidence, measure_canopy_features


def _measure(rgb, foliage, roi, **evidence):
    return measure_canopy_features(
        rgb,
        foliage,
        roi,
        evidence=CanopyFeatureEvidence(**evidence),
    )


def test_visibility_color_and_confirmed_absence_keep_validity_distinct():
    roi = np.ones((10, 10), dtype=bool)
    foliage = np.zeros_like(roi)
    foliage.flat[:20] = True
    rgb = np.zeros((10, 10, 3), dtype=np.uint8)
    rgb[foliage] = np.tile(((255, 255, 0), (0, 255, 0)), (10, 1))

    values, valid, _ = _measure(rgb, foliage, roi, roi_reliable=True, foliage_reliable=True)
    np.testing.assert_allclose(values[:4], [0.2, 90.0, 1.0, 1.0], rtol=0, atol=1e-12)
    assert valid[:4].all()
    assert not valid[4:].any()

    empty = np.zeros_like(roi)
    absent_values, absent_valid, _ = _measure(
        rgb, empty, roi, roi_reliable=True, confirmed_absent=True
    )
    unknown_values, unknown_valid, _ = _measure(rgb, empty, roi, roi_reliable=True)
    assert absent_values[0] == unknown_values[0] == 0
    assert absent_valid[0] and not unknown_valid[0]
    assert not absent_valid[1:].any()


def test_achromatic_hue_is_invalid_but_saturation_and_value_are_measured():
    foliage = np.ones((2, 2), dtype=bool)
    rgb = np.full((2, 2, 3), 128, dtype=np.uint8)
    values, valid, diagnostics = _measure(
        rgb,
        foliage,
        foliage,
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert not valid[1]
    assert valid[2] and valid[3]
    assert values[2] == 0
    assert values[3] == 128 / 255
    assert diagnostics["invalid_features"]["X10"] == "achromatic_foliage"


def test_hue_wrap_uses_arithmetic_mean_and_reports_diagnostic():
    foliage = np.ones((1, 2), dtype=bool)
    rgb = np.array([[[255, 0, 8], [255, 8, 0]]], dtype=np.uint8)
    values, valid, diagnostics = _measure(
        rgb,
        foliage,
        foliage,
        roi_reliable=True,
        foliage_reliable=True,
    )
    assert valid[1]
    assert values[1] == 180
    assert diagnostics["hue_wraparound_possible"]


def test_geometry_uses_inclusive_bbox_and_uppermost_tied_widest_row():
    foliage = np.zeros((14, 14), dtype=bool)
    foliage[1:12, 1:12] = True
    rgb = np.zeros((14, 14, 3), dtype=np.uint8)
    values, valid, _ = _measure(
        rgb,
        foliage,
        np.ones_like(foliage),
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert valid[4:8].all()
    assert values[4] == 1
    assert values[5] == 1
    np.testing.assert_allclose(values[6], np.pi / 4, rtol=0, atol=1e-12)
    assert values[7] == 0

    tied = np.zeros((8, 8), dtype=bool)
    tied[2, 2:5] = True
    tied[3, 1:6] = True
    tied[4, 1:6] = True
    tied_values, tied_valid, _ = _measure(
        np.zeros((8, 8, 3), dtype=np.uint8),
        tied,
        np.ones_like(tied),
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert tied_valid[7]
    assert tied_values[7] == 1 / 3

    outer_span = np.zeros((8, 8), dtype=bool)
    outer_span[2, 1:5] = True
    outer_span[3, (0, 4)] = True
    outer_span[4, (0, 4)] = True
    span_values, span_valid, _ = _measure(
        np.zeros((8, 8, 3), dtype=np.uint8),
        outer_span,
        np.ones_like(outer_span),
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert span_valid[7]
    assert span_values[7] == 1 / 3


def test_solidity_counts_foreground_against_containing_raster_hull():
    foliage = np.ones((2, 5), dtype=bool)
    foliage[:, 2] = False
    values, valid, _ = _measure(
        np.zeros((2, 5, 3), dtype=np.uint8),
        foliage,
        np.ones_like(foliage),
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert valid[4]
    assert values[4] == 0.8


def test_unreliable_roi_invalidates_visibility_and_bad_support_is_rejected():
    roi = np.ones((4, 4), dtype=bool)
    foliage = np.zeros_like(roi)
    foliage[1, 1] = True
    values, valid, _ = _measure(
        np.zeros((4, 4, 3), dtype=np.uint8),
        foliage,
        roi,
        foliage_reliable=True,
    )
    assert values[0] == 0
    assert not valid[0]

    outside = foliage.copy()
    outside[0, 0] = True
    outside_roi = roi.copy()
    outside_roi[0, 0] = False
    _, outside_valid, outside_diagnostics = _measure(
        np.zeros((4, 4, 3), dtype=np.uint8),
        outside,
        outside_roi,
        roi_reliable=True,
        foliage_reliable=True,
    )
    assert not outside_valid.any()
    assert outside_diagnostics["invalid_features"]["X9"] == "foliage_outside_roi"


def test_clipping_invalidates_geometry_without_discarding_visibility():
    foliage = np.ones((4, 4), dtype=bool)
    rgb = np.zeros((4, 4, 3), dtype=np.uint8)
    rgb[:, :, 0] = 255
    values, valid, diagnostics = _measure(
        rgb,
        foliage,
        foliage,
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
        clipped=True,
    )
    assert valid[0] and valid[1:4].all()
    assert not valid[4:].any()
    assert diagnostics["invalid_features"]["X13"] == "canopy_geometry_clipped"


def test_degenerate_geometry_is_not_reported_as_a_shape():
    foliage = np.zeros((4, 4), dtype=bool)
    foliage[1:3, 2] = True
    _, valid, diagnostics = _measure(
        np.zeros((4, 4, 3), dtype=np.uint8),
        foliage,
        np.ones_like(foliage),
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert not valid[4:].any()
    assert diagnostics["invalid_features"]["X13"] == "degenerate_canopy_geometry"


def test_collinear_pixels_have_no_convex_hull_area_for_solidity():
    foliage = np.zeros((4, 4), dtype=bool)
    foliage[1, 1] = True
    foliage[2, 2] = True
    _, valid, diagnostics = _measure(
        np.zeros((4, 4, 3), dtype=np.uint8),
        foliage,
        np.ones_like(foliage),
        roi_reliable=True,
        foliage_reliable=True,
        geometry_reliable=True,
    )
    assert not valid[4]
    assert diagnostics["invalid_features"]["X13"] == "degenerate_convex_hull"
