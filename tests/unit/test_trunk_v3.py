"""Synthetic checks for the bounded V3 trainer and inference entry point."""

from dataclasses import replace

import joblib
import numpy as np
import pytest

from experiments.p03_v3.development import RegionSplit, read_region_split, sha_file
from experiments.p03_v3.run import fit_random_forest, scores, summarize_benchmark
from tree_cbir.segmentation import trunk_v3
from tree_cbir.segmentation.region_features import (
    FEATURE_DIMENSION,
    FEATURE_SPECS,
    RegionFeatureMatrix,
)
from tree_cbir.segmentation.superpixels import SuperpixelMap
from tree_cbir.segmentation.trunk_v3 import V3_SLIC, load_trusted_v3_model, predict_trunk_v3


def example_split(role="train"):
    rng = np.random.default_rng(41)
    features = rng.normal(size=(15, FEATURE_DIMENSION))
    features[:7, 0] -= 5
    features[7:14, 0] += 5
    return RegionSplit(
        role=role,
        features=features,
        labels=np.array([0] * 7 + [1] * 7 + [-1], dtype=np.int8),
        image_ids=np.array(["8.jpg"] * 15),
        region_ids=np.arange(15, dtype=np.int32),
        region_areas=np.full(15, 100, dtype=np.int64),
        overlaps=np.array([0.1] * 7 + [0.95] * 7 + [0.5]),
        fit_weights=np.array([1.0] * 14 + [0.0]),
    )


def test_train_is_reproducible_and_ignores_ambiguous_rows():
    training = example_split()
    original = fit_random_forest(training)
    features = training.features.copy()
    features[-1] = 99999
    altered = fit_random_forest(replace(training, features=features))
    np.testing.assert_array_equal(
        original.predict_proba(training.features[:14]),
        altered.predict_proba(training.features[:14]),
    )
    assert original.n_features_in_ == FEATURE_DIMENSION
    assert original.n_estimators == 128


def test_fit_rejects_validation_and_unbalanced_source():
    with pytest.raises(ValueError, match="requires train-role"):
        fit_random_forest(example_split("val"))
    training = example_split()
    weights = training.fit_weights.copy()
    weights[0] = 2
    with pytest.raises(ValueError, match="class-balanced"):
        fit_random_forest(replace(training, fit_weights=weights))


def test_dataset_rejects_duplicate_region_identity_and_label_leakage_in_rows():
    training = example_split()
    wrong_ids = training.region_ids.copy()
    wrong_ids[1] = wrong_ids[0]
    with pytest.raises(ValueError, match="unique and ordered"):
        replace(training, region_ids=wrong_ids)
    labels = training.labels.copy()
    labels[0] = 1
    with pytest.raises(ValueError, match="invalid region labels"):
        replace(training, labels=labels)


@pytest.mark.parametrize("mode", ["train", "val"])
def test_npz_loader_requires_matching_split_marker_and_feature_order(tmp_path, mode):
    source = example_split(role=mode)
    path = tmp_path / "regions.npz"

    def save(names, split):
        np.savez(
            path,
            X=source.features,
            y=source.labels,
            image_id=source.image_ids,
            superpixel_id=source.region_ids,
            region_area=source.region_areas,
            overlap=source.overlaps,
            sample_weight_image_class_balanced=source.fit_weights,
            feature_names=np.array(names),
            split=np.full(source.labels.size, split),
        )

    names = [spec.name for spec in FEATURE_SPECS]
    save(names, mode)
    assert read_region_split(path, mode).names == {"8.jpg"}
    save(names[::-1], mode)
    with pytest.raises(ValueError, match="names/order"):
        read_region_split(path, mode)
    save(names, "val" if mode == "train" else "train")
    with pytest.raises(ValueError, match="outside the requested split"):
        read_region_split(path, mode)


def test_model_checksum_is_required_before_deserialization(tmp_path, monkeypatch):
    path = tmp_path / "model.joblib"
    joblib.dump(fit_random_forest(example_split()), path)
    loaded = load_trusted_v3_model(path, sha256=sha_file(path))
    assert loaded.n_features_in_ == FEATURE_DIMENSION
    monkeypatch.setattr(joblib, "load", lambda *_: pytest.fail("unverified model was loaded"))
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        load_trusted_v3_model(path, sha256="0" * 64)


def test_inference_accepts_rgb_alone_and_maps_thresholded_region_probabilities(monkeypatch):
    training = example_split()
    model = fit_random_forest(training)
    rgb = np.zeros((1024, 768, 3), dtype=np.uint8)
    ids = np.array([0, 1], dtype=np.int32)
    labels = np.zeros(rgb.shape[:2], dtype=np.int32)
    labels[512:] = 1
    regions = SuperpixelMap(labels, 2, ids, np.array([512 * 768] * 2), 0.0, V3_SLIC)

    def partition(image, config):
        assert image is rgb and config == V3_SLIC
        return regions

    def descriptors(image, partition_result):
        assert image is rgb and partition_result is regions
        return RegionFeatureMatrix(training.features[[0, 7]], ids, FEATURE_SPECS, 0.0)

    monkeypatch.setattr(trunk_v3, "generate_superpixels", partition)
    monkeypatch.setattr(trunk_v3, "extract_region_features", descriptors)
    monkeypatch.setattr(
        model, "predict_proba", lambda _features: np.array([[0.51, 0.49], [0.5, 0.5]])
    )
    result = predict_trunk_v3(rgb, model)
    np.testing.assert_allclose(result.trunk_probability, [0.49, 0.5])
    assert result.mask.dtype == bool and result.mask.shape == (1024, 768)
    assert not result.mask[:512].any() and result.mask[512:].all()
    with pytest.raises(ValueError, match="canonical RGB"):
        predict_trunk_v3(rgb[1:], model)


def test_metrics_keep_pixel_errors_and_pairing():
    reference = np.array([[True, True], [False, False]])
    picture = {"width": 1, "base": (0.5, 0), "upper": (0.5, 0)}
    perfect = scores(reference, reference, picture)
    half = scores(np.array([[True, False], [True, False]]), reference, picture)
    assert half["iou"] == pytest.approx(1 / 3)
    assert half["false_positive_pixels"] == half["false_negative_pixels"] == 1
    assert perfect["usable"] and not half["usable"]
    report = summarize_benchmark(
        [
            {
                "image": "8.jpg",
                "width_bucket": "thin",
                "short_visible_span": True,
                "occluded_tag": False,
                "oracle_iou": 1.0,
                "oracle_iou_gap_v3": 2 / 3,
                "hybrid": {**perfect, "seconds": 2.0},
                "v3": {**half, "seconds": 1.0},
            }
        ]
    )
    assert report["hybrid_usable_lost"] == ["8.jpg"]
    assert not report["development_proposal_criteria_met"]
    assert report["groups"]["occluded_tagged"]["n"] == 0
