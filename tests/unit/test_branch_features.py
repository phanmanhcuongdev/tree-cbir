import numpy as np

from tree_cbir.features.branch import BranchFeatureEvidence, measure_branch_features


def _measure(branch, roi, skeleton, **evidence):
    return measure_branch_features(
        branch,
        roi,
        skeleton,
        evidence=BranchFeatureEvidence(**evidence),
        image_diagonal_px=1280,
    )


def test_branch_area_skeleton_length_and_unbranched_zero():
    roi = np.ones((10, 10), dtype=bool)
    branch = np.zeros_like(roi)
    branch[2:5, 2:7] = True
    skeleton = np.zeros_like(roi)
    skeleton[3, 2:6] = True

    values, valid, diagnostics = _measure(
        branch,
        roi,
        skeleton,
        roi_reliable=True,
        branch_reliable=True,
        skeleton_reliable=True,
        topology_reliable=True,
    )
    np.testing.assert_allclose(values, [0.15, 3 / 1280, 0], rtol=0, atol=1e-12)
    assert valid.all()
    assert diagnostics["junction_count"] == 0


def test_confirmed_absence_zero_differs_from_unknown_empty():
    roi = np.ones((5, 5), dtype=bool)
    empty = np.zeros_like(roi)
    absent_values, absent_valid, _ = _measure(
        empty, roi, None, roi_reliable=True, confirmed_absent=True
    )
    unknown_values, unknown_valid, _ = _measure(empty, roi, None, roi_reliable=True)
    assert absent_values[0] == unknown_values[0] == 0
    assert absent_valid[0] and not unknown_valid.any()


def test_t_junction_is_one_cluster_and_singleton_has_zero_length():
    roi = np.ones((7, 7), dtype=bool)
    branch = np.zeros_like(roi)
    branch[1:6, 1:6] = True
    tee = np.zeros_like(roi)
    tee[1:6, 3] = True
    tee[3, 1:6] = True
    values, valid, _ = _measure(
        branch,
        roi,
        tee,
        roi_reliable=True,
        branch_reliable=True,
        skeleton_reliable=True,
        topology_reliable=True,
    )
    assert valid[1:].all()
    assert values[2] == 1

    singleton = np.zeros_like(roi)
    singleton[3, 3] = True
    singleton_values, singleton_valid, _ = _measure(
        singleton,
        roi,
        singleton,
        roi_reliable=True,
        branch_reliable=True,
        skeleton_reliable=True,
        topology_reliable=True,
    )
    assert singleton_valid[1:].all()
    assert singleton_values[1] == singleton_values[2] == 0


def test_skeleton_link_rule_suppresses_diagonal_shortcut():
    roi = np.ones((3, 3), dtype=bool)
    skeleton = np.zeros_like(roi)
    skeleton[0, 0:2] = True
    skeleton[1, 1] = True
    values, valid, _ = _measure(
        skeleton,
        roi,
        skeleton,
        roi_reliable=True,
        branch_reliable=True,
        skeleton_reliable=True,
        topology_reliable=True,
    )
    assert valid[1]
    assert values[1] == 2 / 1280


def test_unreliable_roi_invalidates_visibility_and_bad_topology_stays_invalid():
    roi = np.ones((5, 5), dtype=bool)
    branch = np.zeros_like(roi)
    branch[1:4, 1:4] = True
    skeleton = np.zeros_like(roi)
    skeleton[2, 1:4] = True
    _, invalid_visibility, _ = _measure(
        branch,
        roi,
        skeleton,
        branch_reliable=True,
        skeleton_reliable=True,
    )
    assert not invalid_visibility[0]

    _, invalid_topology, diagnostics = _measure(
        branch,
        roi,
        skeleton,
        roi_reliable=True,
        branch_reliable=True,
        skeleton_reliable=True,
    )
    assert invalid_topology[0] and invalid_topology[1]
    assert not invalid_topology[2]
    assert diagnostics["invalid_features"]["X19"] == "unreliable_branch_topology"


def test_out_of_roi_branch_is_not_measured():
    roi = np.ones((5, 5), dtype=bool)
    roi[0, 0] = False
    branch = np.zeros_like(roi)
    branch[0, 0] = True
    values, valid, diagnostics = _measure(
        branch,
        roi,
        branch,
        roi_reliable=True,
        branch_reliable=True,
        skeleton_reliable=True,
        topology_reliable=True,
    )
    assert not valid.any()
    assert not values.any()
    assert diagnostics["invalid_features"]["X17"] == "branch_outside_roi"
