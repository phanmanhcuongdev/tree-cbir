import os
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import numpy as np
import psycopg
import pytest

from tree_cbir.redesign_database import StructureObservation, publish_gallery, read_gallery
from tree_cbir.services.dataset import DatasetImage


@pytest.mark.integration
def test_postgres_redesign_round_trip_and_replay():
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        pytest.skip("PostgreSQL not configured")
    name = f"test-{uuid4()}"
    observation = StructureObservation(
        DatasetImage("image.jpg", Path("example.jpg"), "1" * 64, "2" * 64),
        np.full(108, 1 / 3),
        True,
        {"quality": "fixture"},
    )
    with psycopg.connect(dsn) as connection:
        checksum = publish_gallery(connection, name, [observation])
        assert publish_gallery(connection, name, [observation]) == checksum
        actual, (record,) = read_gallery(connection, name)
        assert actual == checksum
        assert record.image == observation.image
        np.testing.assert_array_equal(record.descriptor, observation.descriptor)
        with pytest.raises(ValueError, match="replay differs"):
            publish_gallery(
                connection, name, [replace(observation, descriptor=np.full(108, 1 / 2))]
            )
        assert read_gallery(connection, name)[0] == checksum
