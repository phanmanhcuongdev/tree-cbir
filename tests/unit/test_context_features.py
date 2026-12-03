from dataclasses import replace

import numpy as np
import pytest

from tree_cbir.config import FeatureGroup
from tree_cbir.features import context
from tree_cbir.features.context import ContextConfig, HSVBand, measure_context_features
from tree_cbir.models import SegmentationResult, SegmentationStatus
from tree_cbir.segmentation.context import observe_context

BANDS = {
    k: HSVBand(h, s, v)
    for k, h, s, v in [
        ("green", (120, 120), (1, 1), (1, 1)),
        ("brown", (0, 0), (1, 1), (0.49, 0.51)),
        ("gray", (0, 360), (0, 0), (0, 0.6)),
        ("blue", (240, 240), (1, 1), (1, 1)),
        ("white", (0, 360), (0, 0), (1, 1)),
    ]
}
CFG = ContextConfig("fixture-swatches-v1", BANDS, 1, 50, 150, 20)


def observe(scene, **changes):
    parts = {g: getattr(scene, g.value) for g in FeatureGroup if g != FeatureGroup.CONTEXT}
    parts.update(changes)
    return observe_context(
        scene.context.result.masks["lower_roi"],
        parts,
        version=scene.context.state.version,
        roi_source="fixture",
        roi_reliable=True,
    )


def test_partition_and_missing_exclusion(synthetic_tree_factory):
    scene = synthetic_tree_factory(incomplete_tree=True)
    obs = observe(scene)
    ground, back = (obs.result.masks[k] for k in ("ground", "background"))
    assert not (ground & back).any()
    np.testing.assert_array_equal(ground | back, ~scene.tree_mask)
    missing = observe(scene, trunk=None)
    for k in ("ground", "background"):
        assert not (scene.root.result.masks["root"] & missing.result.masks[k]).any()
    assert missing.result.diagnostics["unresolved_components"] == ["trunk"]
    assert not measure_context_features(scene.rgb, missing, CFG).valid.any()


@pytest.mark.parametrize("foliage,valid", [("unknown", False), ("leafless", True)])
def test_missing_vs_confirmed_empty(synthetic_tree_factory, foliage, valid):
    scene = synthetic_tree_factory(foliage_case=foliage)
    obs = observe(scene)
    assert (obs.state.status == SegmentationStatus.RELIABLE) == valid
    assert bool(measure_context_features(scene.rgb, obs, CFG).valid.all()) == valid


def test_twelve_hand_measured_features(synthetic_tree_factory, monkeypatch):
    scene = synthetic_tree_factory()
    rgb = np.zeros_like(scene.rgb)
    masks = {}
    for y, name, colors in [
        (10, "ground", [(0, 255, 0), (128, 0, 0), (96, 96, 96), (0, 255, 0)]),
        (20, "background", [(0, 0, 255), (0, 255, 0), (255, 255, 255), (0, 0, 255)]),
    ]:
        mask = np.zeros_like(scene.tree_mask)
        mask[y, 10:14] = True
        masks[name] = mask
        rgb[y, 10:14] = colors
    obs = replace(observe(scene), result=SegmentationResult(masks))
    edges = np.zeros_like(scene.tree_mask)
    edges[10, 11:13] = True
    edges[20, 13] = True
    edges[22, :] = True
    monkeypatch.setattr(context, "canny", lambda *args: edges)
    segments = np.array([[8, 10, 12, 10], [12, 10, 8, 10], [11, 20, 15, 20]])
    monkeypatch.setattr(context, "hough_lines", lambda *args: segments)
    got = measure_context_features(rgb, obs, CFG)
    assert got.valid.all()
    np.testing.assert_allclose(
        got.values,
        [
            0.5,
            0.25,
            0.25,
            np.var([150, 38, 96, 150]),
            0.5,
            0.5,
            0.5,
            0.25,
            0.25,
            np.var([29, 150, 255, 29]),
            0.25,
            0.5,
        ],
    )
    masks["ground"][10, 11] = False
    assert context.line_density(segments, masks["ground"]) == 0
    cfg = replace(CFG, min_pixels=4, colors={})
    out = measure_context_features(rgb, obs, cfg)
    assert out.valid.tolist() == [False] * 9 + [True] * 3


def test_hue_wrap_and_endpoints():
    band = HSVBand((350, 10), (0.3, 0.5), (0.2, 0.7))
    np.testing.assert_array_equal(
        band.select(np.array([350, 10, 11, 349, 0]), 0.3, 0.7), [True, True, False, False, True]
    )
