import os
from pathlib import Path
from uuid import uuid4

import numpy as np
import psycopg
import pytest

from tree_cbir.config import FEATURE_DIMENSION
from tree_cbir.database import apply_migrations, load_fit
from tree_cbir.models import (
    ExtractionProfile,
    ExtractionProfileKind,
    FeatureExtractionResult,
)
from tree_cbir.services.dataset import (
    DatasetImage,
    persist_gallery_batch,
    prepare_gallery_batch,
    read_gallery_batch,
)


def _result(profile, offset):
    values = np.arange(FEATURE_DIMENSION, dtype=np.float64) + offset
    valid = np.ones(FEATURE_DIMENSION, dtype=bool)
    return FeatureExtractionResult(values, valid, profile=profile)


@pytest.mark.integration
def test_gallery_migration_persistence_fit_and_replay():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        pytest.skip("DATABASE_URL not configured; run after compose service is healthy")

    manifest_id = f"synthetic-{uuid4()}"
    profile = ExtractionProfile(
        f"synthetic-{uuid4()}",
        "1",
        ExtractionProfileKind.FIXTURE,
        {},
    )
    images = (
        DatasetImage(
            f"tree-{uuid4()}",
            Path("synthetic/tree-a.png"),
            "a" * 64,
            "b" * 64,
        ),
        DatasetImage(
            f"tree-{uuid4()}",
            Path("synthetic/tree-b.png"),
            "c" * 64,
            "d" * 64,
        ),
        DatasetImage(
            f"tree-{uuid4()}",
            Path("synthetic/tree-c.png"),
            "e" * 64,
            "f" * 64,
        ),
    )
    results = {
        images[0].image_id: _result(profile, 0),
        images[1].image_id: _result(profile, 1 / 3),
        images[2].image_id: _result(profile, 2),
    }
    batch = prepare_gallery_batch(
        images,
        manifest_id=manifest_id,
        profile=profile,
        extract=lambda image: results[image.image_id],
    )

    with psycopg.connect(database_url) as connection:
        apply_migrations(connection)
        fit = persist_gallery_batch(connection, batch)
        loaded_fit = load_fit(connection, fit.fit_id)
        assert loaded_fit.fit_id == fit.fit_id
        loaded = read_gallery_batch(connection, manifest_id, profile)
        assert loaded.manifest_sha256 == batch.manifest_sha256
        assert loaded.fit.fit_id == fit.fit_id
        assert np.array_equal(loaded.fit.active, fit.active)
        by_id = {item.image.image_id: item for item in loaded.observations}
        for expected in batch.observations:
            actual = by_id[expected.image.image_id]
            assert actual.image == expected.image
            assert np.array_equal(actual.extraction.values, expected.extraction.values)
            assert np.array_equal(actual.extraction.valid, expected.extraction.valid)
            assert np.array_equal(actual.normalized.values, expected.normalized.values)
        rows = connection.execute(
            """
            SELECT image_id, fit_id, cardinality(validity), group_values,
                   raw_values, normalized_values
            FROM feature_observations
            WHERE manifest_id = %s AND profile_id = %s
            ORDER BY image_id
            """,
            (manifest_id, profile.identity),
        ).fetchall()
        assert len(rows) == 3
        assert all(row[1] == fit.fit_id and row[2] == FEATURE_DIMENSION for row in rows)
        groups_by_image = {row[0]: row[3] for row in rows}
        assert groups_by_image[images[0].image_id]["canopy"]["values"] == list(range(9, 17))
        assert groups_by_image[images[1].image_id]["canopy"]["values"] == [
            x + 1 / 3 for x in range(9, 17)
        ]
        assert groups_by_image[images[2].image_id]["canopy"]["values"] == list(range(11, 19))
        decimal_row = next(row for row in rows if row[0] == images[1].image_id)
        assert decimal_row[4].to_numpy()[0] == np.float32(1 / 3)
        assert decimal_row[5].to_numpy()[0] == np.float32(1 / 6)
        assert float(decimal_row[5].to_numpy()[0]) != 1 / 6

        assert persist_gallery_batch(connection, batch).fit_id == fit.fit_id
        count = connection.execute(
            """
            SELECT count(*) FROM feature_observations
            WHERE manifest_id = %s AND profile_id = %s
            """,
            (manifest_id, profile.identity),
        ).fetchone()[0]
        assert count == 3

        changed_results = {
            images[0].image_id: _result(profile, 0),
            images[1].image_id: _result(profile, 1.5),
            images[2].image_id: _result(profile, 2),
        }
        changed = prepare_gallery_batch(
            images,
            manifest_id=manifest_id,
            profile=profile,
            extract=lambda image: changed_results[image.image_id],
        )
        assert changed.fit.fit_id == fit.fit_id
        with pytest.raises(ValueError, match="observation replay differs"):
            persist_gallery_batch(connection, changed)
        remaining = connection.execute(
            """
            SELECT count(*) FROM feature_observations
            WHERE manifest_id = %s AND profile_id = %s AND fit_id = %s
            """,
            (manifest_id, profile.identity, fit.fit_id),
        ).fetchone()[0]
        assert remaining == 3

        # Same float32 raw value, different source float64 observation.
        results[images[1].image_id] = _result(profile, 1 / 3 + 1e-9)
        same_float4 = prepare_gallery_batch(
            images,
            manifest_id=manifest_id,
            profile=profile,
            extract=lambda image: results[image.image_id],
        )
        with pytest.raises(ValueError, match="observation replay differs"):
            persist_gallery_batch(connection, same_float4)
