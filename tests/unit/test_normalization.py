from pathlib import Path

import numpy as np
import pytest

from tree_cbir.config import FEATURE_DIMENSION
from tree_cbir.models import (
    ExtractionProfile,
    ExtractionProfileKind,
    FeatureExtractionResult,
)
from tree_cbir.normalization import fit_minmax, normalize_features
from tree_cbir.services.dataset import DatasetImage, normalize_query, prepare_gallery_batch


def _gallery():
    values = np.full((3, FEATURE_DIMENSION), np.nan, dtype=np.float64)
    valid = np.zeros((3, FEATURE_DIMENSION), dtype=bool)
    values[:2, 0] = (0.0, 10.0)
    valid[:2, 0] = True
    values[:, 1] = (5.0, 99.0, 5.0)
    valid[:, 1] = (True, False, True)
    return values, valid


def test_fit_uses_only_valid_values_and_tracks_constant_and_unavailable_dims():
    values, valid = _gallery()
    fit = fit_minmax(
        values,
        valid,
        feature_profile_id="extractor-v1",
        fit_manifest_id="gallery-fixture-v1",
    )
    assert fit.minimum[0] == 0 and fit.maximum[0] == 10
    assert fit.valid_counts[0] == 2 and fit.active[0]
    assert fit.minimum[1] == fit.maximum[1] == 5
    assert fit.valid_counts[1] == 2 and not fit.active[1]
    assert fit.valid_counts[2] == 0 and not fit.active[2]
    assert fit.fit_id.startswith("minmax-v1:")
    assert not fit.minimum.flags.writeable


def test_frozen_fit_normalizes_constants_and_reports_clipped_outliers():
    values, valid = _gallery()
    fit = fit_minmax(
        values,
        valid,
        feature_profile_id="extractor-v1",
        fit_manifest_id="gallery-fixture-v1",
    )
    query = np.zeros(FEATURE_DIMENSION, dtype=np.float64)
    query_valid = np.zeros(FEATURE_DIMENSION, dtype=bool)
    query[0:3] = (12.0, 7.0, 3.0)
    query_valid[0:3] = True
    normalized = normalize_features(
        query,
        query_valid,
        fit=fit,
        feature_profile_id="extractor-v1",
    )
    assert normalized.values[0] == 1
    assert normalized.values[1] == 0
    assert normalized.valid[0] and normalized.valid[1]
    assert not normalized.valid[2] and normalized.unavailable[2]
    assert normalized.above_range[0] and normalized.above_range[1]
    assert normalized.fit_id == fit.fit_id


def test_unclipped_profile_keeps_out_of_range_values_and_valid_zero():
    values, valid = _gallery()
    fit = fit_minmax(
        values,
        valid,
        feature_profile_id="extractor-v1",
        fit_manifest_id="gallery-fixture-v1",
        clip_out_of_range=False,
    )
    query = np.zeros(FEATURE_DIMENSION, dtype=np.float64)
    query_valid = np.zeros(FEATURE_DIMENSION, dtype=bool)
    query[0] = -5
    query_valid[0] = True
    normalized = normalize_features(
        query,
        query_valid,
        fit=fit,
        feature_profile_id="extractor-v1",
    )
    assert normalized.values[0] == -0.5
    assert normalized.valid[0] and normalized.below_range[0]


def test_normalization_rejects_mixed_profile_and_nonfinite_valid_data():
    values, valid = _gallery()
    fit = fit_minmax(
        values,
        valid,
        feature_profile_id="extractor-v1",
        fit_manifest_id="gallery-fixture-v1",
    )
    with pytest.raises(ValueError, match="incompatible"):
        normalize_features(
            np.zeros(FEATURE_DIMENSION),
            np.ones(FEATURE_DIMENSION, dtype=bool),
            fit=fit,
            feature_profile_id="extractor-v2",
        )
    with pytest.raises(ValueError, match="finite"):
        fit_minmax(
            values,
            np.ones_like(valid),
            feature_profile_id="extractor-v1",
            fit_manifest_id="gallery-fixture-v1",
        )


def test_normalizer_accepts_multiple_query_rows_and_preserves_input_shape():
    values, valid = _gallery()
    fit = fit_minmax(
        values,
        valid,
        feature_profile_id="extractor-v1",
        fit_manifest_id="gallery-fixture-v1",
    )
    queries = np.zeros((2, FEATURE_DIMENSION), dtype=np.float64)
    query_valid = np.zeros_like(queries, dtype=bool)
    queries[:, 0] = (0, 5)
    query_valid[:, 0] = True
    normalized = normalize_features(
        queries,
        query_valid,
        fit=fit,
        feature_profile_id="extractor-v1",
    )
    np.testing.assert_array_equal(normalized.values[:, 0], [0, 0.5])
    assert normalized.values.shape == queries.shape
    assert normalized.valid.shape == query_valid.shape


def _gallery_profile(name="fixture-gallery"):
    return ExtractionProfile(name, "1", ExtractionProfileKind.FIXTURE, {})


def _dataset_image(image_id, *, source_hash="a", standardized_hash="b"):
    return DatasetImage(
        image_id,
        source_path=Path(f"synthetic\\{image_id}.png"),
        source_sha256=source_hash * 64,
        standardized_sha256=standardized_hash * 64,
    )


def _profiled_extraction(profile, values, valid):
    return FeatureExtractionResult(
        np.asarray(values, dtype=np.float64),
        np.asarray(valid, dtype=bool),
        profile=profile,
    )


def test_gallery_batch_fits_valid_observations_and_hashes_manifest_order_independently():
    profile = _gallery_profile()
    values = []
    validity = []
    for first, second in ((0.0, 5.0), (10.0, 5.0)):
        row = np.full(FEATURE_DIMENSION, np.nan, dtype=np.float64)
        mask = np.zeros(FEATURE_DIMENSION, dtype=bool)
        row[:2] = (first, second)
        mask[:2] = True
        values.append(row)
        validity.append(mask)
    extractions = {
        "oak-a": _profiled_extraction(profile, values[0], validity[0]),
        "oak-b": _profiled_extraction(profile, values[1], validity[1]),
    }

    batch = prepare_gallery_batch(
        (_dataset_image("oak-a"), _dataset_image("oak-b")),
        manifest_id="gallery-fixture-v1",
        profile=profile,
        extract=lambda image: extractions[image.image_id],
    )
    reordered = prepare_gallery_batch(
        (_dataset_image("oak-b"), _dataset_image("oak-a")),
        manifest_id="gallery-fixture-v1",
        profile=profile,
        extract=lambda image: extractions[image.image_id],
    )

    assert batch.fit.minimum[0] == 0 and batch.fit.maximum[0] == 10
    assert batch.fit.minimum[1] == batch.fit.maximum[1] == 5
    assert batch.fit.valid_counts[2] == 0
    assert batch.fit.feature_profile_id == profile.identity
    assert batch.fit.fit_manifest_id == "gallery-fixture-v1"
    assert len(batch.manifest_sha256) == 64
    assert batch.manifest_sha256 == reordered.manifest_sha256
    assert len(batch.observations) == 2
    assert batch.observations[0].normalized.values[0] == 0
    assert batch.observations[1].normalized.values[0] == 1
    assert not batch.observations[0].normalized.valid[2]


def test_query_reuses_frozen_fit_without_refitting():
    profile = _gallery_profile()
    gallery = np.zeros((2, FEATURE_DIMENSION), dtype=np.float64)
    gallery[:, 0] = (0, 10)
    valid = np.zeros_like(gallery, dtype=bool)
    valid[:, 0] = True
    fit = fit_minmax(
        gallery,
        valid,
        feature_profile_id=profile.identity,
        fit_manifest_id="gallery-v1",
    )
    query = np.zeros(FEATURE_DIMENSION, dtype=np.float64)
    query[0] = 15
    query_valid = np.zeros(FEATURE_DIMENSION, dtype=bool)
    query_valid[0] = True
    normalized = normalize_query(_profiled_extraction(profile, query, query_valid), fit)

    assert normalized.fit_id == fit.fit_id
    assert normalized.above_range[0]
    assert normalized.values[0] == 1


def test_gallery_batch_rejects_duplicate_ids_non_gallery_and_mixed_profiles():
    profile = _gallery_profile()
    row = np.zeros(FEATURE_DIMENSION, dtype=np.float64)
    valid = np.ones(FEATURE_DIMENSION, dtype=bool)
    extraction = _profiled_extraction(profile, row, valid)
    with pytest.raises(ValueError, match="duplicate image IDs"):
        prepare_gallery_batch(
            (_dataset_image("same"), _dataset_image("same")),
            manifest_id="gallery-v1",
            profile=profile,
            extract=lambda _: extraction,
        )
    with pytest.raises(ValueError, match="only gallery"):
        DatasetImage(
            "query",
            source_path=Path("query.png"),
            source_sha256="a" * 64,
            standardized_sha256="b" * 64,
            split="test",
        )
    with pytest.raises(ValueError, match="incompatible profile"):
        prepare_gallery_batch(
            (_dataset_image("one"),),
            manifest_id="gallery-v1",
            profile=profile,
            extract=lambda _: _profiled_extraction(_gallery_profile("other"), row, valid),
        )


def test_dataset_image_requires_canonical_hashes():
    with pytest.raises(ValueError, match="lowercase hex"):
        DatasetImage(
            "bad",
            source_path=Path("bad.png"),
            source_sha256="not-a-hash",
            standardized_sha256="b" * 64,
        )
