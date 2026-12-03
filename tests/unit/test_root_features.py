from dataclasses import replace
from math import sqrt

import numpy as np
import pytest

from tree_cbir.component_contracts import Measurement, MeasurementQuality
from tree_cbir.features.root import RootMeasurementConfig, measure_root_features
from tree_cbir.models import SegmentationStatus
from tree_cbir.segmentation.root import observe_roots

CONFIG = RootMeasurementConfig(anchor_widths=0.25, min_departure_px=1)
MEASURED = MeasurementQuality.MEASURED


def test_all_six_on_known_strip(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    edges = np.zeros_like(scene.tree_mask)
    edges[820, 325:330] = True
    edges[0] = True
    result = measure_root_features(scene.root, scene.trunk, edges, CONFIG)
    assert result.valid.all()
    np.testing.assert_allclose(
        result.values,
        [575 / 22050, 114 / 768, 5 / 23, 114 / 1280, 2, 5 / 575],
        atol=1e-9,
        rtol=0,
    )
    assert result.diagnostics["invalid_features"] == {}


@pytest.mark.parametrize("case", ["missing", "uncertain_base", "unreliable_width"])
def test_estimated_roi_does_not_certify_observation(synthetic_tree_factory, case):
    scene = synthetic_tree_factory(trunk_case=case)
    result = measure_root_features(scene.root, scene.trunk, scene.tree_mask, CONFIG)
    assert not result.valid.any()
    assert len(result.diagnostics["invalid_features"]) == 6


@pytest.mark.parametrize(
    "width",
    [Measurement(), Measurement(0, MEASURED), Measurement(23, MeasurementQuality.UNRELIABLE)],
)
def test_positive_measured_width_required_only_where_used(synthetic_tree_factory, width):
    scene = synthetic_tree_factory()
    trunk = replace(scene.trunk, geometry=replace(scene.trunk.geometry, width=width))
    result = measure_root_features(scene.root, trunk, scene.tree_mask, CONFIG)
    assert result.valid.tolist() == [False, True, False, True, False, True]


@pytest.mark.parametrize("confirmed", [True, False])
def test_empty_observation(synthetic_tree_factory, confirmed):
    scene = synthetic_tree_factory()
    status = SegmentationStatus.CONFIRMED_ABSENT if confirmed else SegmentationStatus.UNCERTAIN
    root = observe_roots(
        np.zeros_like(scene.tree_mask),
        scene.root.result.masks["root_roi"],
        state=replace(scene.root.state, status=status),
        roi_quality=MEASURED,
        roi_source="fixture",
    )
    result = measure_root_features(root, scene.trunk, scene.tree_mask, CONFIG)
    assert result.valid.tolist() == [confirmed, False, False, False, False, False]
    assert not result.values.any()


def test_small_mask_area_density_and_adapter(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    roi = np.zeros_like(scene.tree_mask)
    roi[812:820, 380:390] = True
    mask = np.zeros_like(roi)
    mask[815:818, 383:387] = True
    edges = np.zeros_like(roi)
    edges[815, 383:386] = True
    edges[0] = True
    root = observe_roots(
        mask, roi, state=scene.root.state, roi_quality=MEASURED, roi_source="fixture"
    )
    result = measure_root_features(root, scene.trunk, edges, CONFIG)
    assert result.values[0] == 0.15 and result.values[5] == 0.25
    assert result.valid[[0, 5]].all()


def test_skeleton_diagonal_and_detached_fragment(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    mask = np.zeros_like(scene.tree_mask)
    mask[820, 380:383] = True
    mask[821, 383] = True
    mask[850, 410] = True
    root = observe_roots(
        mask,
        scene.root.result.masks["root_roi"],
        state=scene.root.state,
        roi_quality=MEASURED,
        roi_source="fixture",
    )
    root = replace(root, geometry=replace(root.geometry, skeleton=Measurement(mask, MEASURED)))
    config = RootMeasurementConfig(anchor_widths=0.11, min_departure_px=1)
    result = measure_root_features(root, scene.trunk, np.zeros_like(mask), config)
    assert result.values[3] == pytest.approx((2 + sqrt(2)) / 1280)
    assert result.valid[4] and result.values[4] == 1
    assert result.valid[5] and result.values[5] == 0


def test_single_vertex_and_unobserved_anchor(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    mask = np.zeros_like(scene.tree_mask)
    mask[850, 410] = True
    root = observe_roots(
        mask,
        scene.root.result.masks["root_roi"],
        state=scene.root.state,
        roi_quality=MEASURED,
        roi_source="fixture",
    )
    result = measure_root_features(root, scene.trunk, mask, CONFIG)
    assert result.valid[[1, 3]].all()
    assert result.values[1] == result.values[3] == 0
    assert not result.valid[4]


def test_clipped_root_retains_only_in_region_measurements(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    roi = scene.root.result.masks["root_roi"]
    mask = np.zeros_like(roi)
    mask[800:805, 380] = True
    root = observe_roots(
        mask, roi, state=scene.root.state, roi_quality=MEASURED, roi_source="fixture"
    )
    result = measure_root_features(root, scene.trunk, mask, CONFIG)
    assert result.valid.tolist() == [True, False, False, False, False, True]


def test_departures_that_rejoin_outside_anchor_count_once(synthetic_tree_factory):
    scene = synthetic_tree_factory()
    mask = np.zeros_like(scene.tree_mask)
    mask[819, 374:395] = True
    mask[819:831, [374, 394]] = True
    mask[830, 374:395] = True
    root = observe_roots(
        mask,
        scene.root.result.masks["root_roi"],
        state=scene.root.state,
        roi_quality=MEASURED,
        roi_source="fixture",
    )
    root = replace(root, geometry=replace(root.geometry, skeleton=Measurement(mask, MEASURED)))
    result = measure_root_features(root, scene.trunk, mask, CONFIG)
    assert result.valid[4] and result.values[4] == 1
