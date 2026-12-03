"""Transactional persistence isolated from the 38-feature baseline."""

import json
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg.types.json import Jsonb

from .config import PROJECT_ROOT
from .features.crown_structure import DIMENSIONS, EXTRACTOR, NORMALIZATION, RANKING, SCHEMA
from .services.dataset import DatasetImage

PROFILE = SCHEMA, EXTRACTOR, NORMALIZATION, RANKING


@dataclass(frozen=True)
class StructureObservation:
    image: DatasetImage
    descriptor: np.ndarray
    usable: bool
    diagnostics: dict

    def __post_init__(self):
        vector = np.asarray(self.descriptor, dtype=np.float32).copy()
        if vector.shape != (DIMENSIONS,) or not np.isfinite(vector).all():
            raise ValueError("expected a finite 108-position descriptor")
        if np.any((vector < 0) | (vector > 1)):
            raise ValueError("descriptor outside natural bounds")
        vector.flags.writeable = False
        object.__setattr__(self, "descriptor", vector)


def _digest(observations):
    identity = sorted(
        (o.image.image_id, o.image.source_sha256, o.image.standardized_sha256) for o in observations
    )
    return sha256(json.dumps(identity, separators=(",", ":")).encode()).hexdigest()


def migrate(connection):
    """Apply an immutable migration in the version-specific namespace."""
    with connection.transaction():
        connection.execute(
            "SELECT pg_advisory_xact_lock(hashtext('tree_cbir_redesign_migrations'))"
        )
        connection.execute("CREATE SCHEMA IF NOT EXISTS tree_cbir_redesign")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS tree_cbir_redesign.migration (
                version text PRIMARY KEY, checksum text NOT NULL
            )
        """)
        paths = sorted((PROJECT_ROOT / "sql" / "redesign").glob("[0-9][0-9][0-9]_*.sql"))
        if not paths:
            raise FileNotFoundError("redesign migrations unavailable")
        for path in paths:
            sql = path.read_text(encoding="utf-8")
            digest = sha256(sql.encode()).hexdigest()
            existing = connection.execute(
                "SELECT checksum FROM tree_cbir_redesign.migration WHERE version = %s",
                (path.stem,),
            ).fetchone()
            if existing is None:
                for statement in sql.split(";"):
                    if statement.strip():
                        connection.execute(statement)
                connection.execute(
                    "INSERT INTO tree_cbir_redesign.migration VALUES (%s, %s)", (path.stem, digest)
                )
            elif existing != (digest,):
                raise ValueError("applied redesign migration has changed")


def publish_gallery(connection, gallery_id, observations):
    records = tuple(observations)
    if not gallery_id.strip() or not records:
        raise ValueError("nonempty gallery required")
    ids = {item.image.image_id for item in records}
    hashes = {item.image.standardized_sha256 for item in records}
    if len(ids) != len(records) or len(hashes) != len(records):
        raise ValueError("duplicate image identity in selected gallery")
    checksum = _digest(records)
    migrate(connection)
    with connection.transaction():
        register_vector(connection)
        connection.execute(
            """
            INSERT INTO tree_cbir_redesign.gallery
                (gallery_id, manifest_sha256, feature_schema, extractor,
                 normalization, ranking, image_count)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (gallery_id) DO NOTHING
        """,
            (gallery_id, checksum, *PROFILE, len(records)),
        )
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                INSERT INTO tree_cbir_redesign.observation
                    (gallery_id, image_id, source_sha256, standardized_sha256, local_path,
                     descriptor, usable, diagnostics)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (gallery_id, image_id) DO NOTHING
            """,
                [
                    (
                        gallery_id,
                        o.image.image_id,
                        o.image.source_sha256,
                        o.image.standardized_sha256,
                        str(o.image.source_path),
                        Vector(o.descriptor),
                        o.usable,
                        Jsonb(o.diagnostics),
                    )
                    for o in records
                ],
            )
        actual_checksum, actual = read_gallery(connection, gallery_id)
        expected = {item.image.image_id: item for item in records}
        if actual_checksum != checksum or any(
            not _same_row(current, expected[current.image.image_id]) for current in actual
        ):
            raise ValueError("redesign gallery replay differs from persisted data")
    return checksum


def _same_row(current, expected):
    return (
        current.image == expected.image
        and np.array_equal(current.descriptor, expected.descriptor)
        and current.usable == expected.usable
        and current.diagnostics == expected.diagnostics
    )


def read_gallery(connection, gallery_id):
    register_vector(connection)
    header = connection.execute(
        """
        SELECT manifest_sha256, feature_schema, extractor, normalization, ranking, image_count
        FROM tree_cbir_redesign.gallery WHERE gallery_id = %s
    """,
        (gallery_id,),
    ).fetchone()
    if header is None or header[1:5] != PROFILE:
        raise ValueError("missing or incompatible redesign gallery")
    checksum, count = header[0], header[5]
    rows = connection.execute(
        """
        SELECT image_id, source_sha256, standardized_sha256, local_path,
               descriptor, usable, diagnostics
        FROM tree_cbir_redesign.observation WHERE gallery_id = %s ORDER BY image_id
    """,
        (gallery_id,),
    ).fetchall()
    records = tuple(
        StructureObservation(
            DatasetImage(i, Path(path), source, canonical), vector.to_numpy(), usable, diagnostics
        )
        for i, source, canonical, path, vector, usable, diagnostics in rows
    )
    if len(records) != count or _digest(records) != checksum:
        raise ValueError("incomplete or mismatched redesign manifest")
    return checksum, records
