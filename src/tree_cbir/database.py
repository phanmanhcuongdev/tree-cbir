"""Versioned PostgreSQL schema migrations and gallery observation persistence."""

from collections.abc import Mapping
from enum import Enum
from hashlib import sha256
from math import isfinite
from pathlib import Path

import numpy as np
from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.types.json import Jsonb

from .config import FEATURE_GROUP_SLICES, PROJECT_ROOT
from .models import ExtractionProfile, FeatureExtractionResult
from .normalization import MinMaxFit, NormalizedFeatures

_MIGRATIONS_DIR = PROJECT_ROOT / "sql" / "migrations"


def apply_migrations(
    connection: Connection, migrations_dir: Path = _MIGRATIONS_DIR
) -> tuple[str, ...]:
    """Apply ordered SQL migrations once and reject edits to applied migrations."""
    migration_paths = sorted(migrations_dir.glob("[0-9][0-9][0-9]_*.sql"))
    if not migration_paths:
        raise FileNotFoundError(f"no SQL migrations found in {migrations_dir}")

    with connection.transaction():
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version text PRIMARY KEY,
                checksum text NOT NULL,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )

    applied_now: list[str] = []
    for path in migration_paths:
        version = path.stem
        migration_sql = path.read_text(encoding="utf-8")
        checksum = sha256(migration_sql.encode("utf-8")).hexdigest()
        with connection.transaction():
            row = connection.execute(
                "SELECT checksum FROM schema_migrations WHERE version = %s",
                (version,),
            ).fetchone()
            if row is not None:
                if row[0] != checksum:
                    raise ValueError(f"applied migration {version} has changed")
                continue
            for statement in migration_sql.split(";"):
                if statement.strip():
                    connection.execute(statement)
            connection.execute(
                "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                (version, checksum),
            )
        applied_now.append(version)
    return tuple(applied_now)


def persist_profile(connection: Connection, profile: ExtractionProfile) -> None:
    versions = {
        group.value: {
            "algorithm": version.algorithm,
            "revision": version.revision,
            "config_version": version.config_version,
        }
        for group, version in profile.component_versions.items()
    }
    connection.execute(
        """
        INSERT INTO extraction_profiles
            (profile_id, name, revision, kind, component_versions)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (profile_id) DO NOTHING
        """,
        (
            profile.identity,
            profile.name,
            profile.revision,
            profile.kind.value,
            Jsonb(versions),
        ),
    )
    stored = connection.execute(
        """
        SELECT name, revision, kind, component_versions
        FROM extraction_profiles WHERE profile_id = %s
        """,
        (profile.identity,),
    ).fetchone()
    if stored != (profile.name, profile.revision, profile.kind.value, versions):
        raise ValueError("stored extraction profile does not match its identity")


def persist_manifest(
    connection: Connection, manifest_id: str, manifest_sha256: str, image_count: int
) -> None:
    if (
        not manifest_id.strip()
        or len(manifest_sha256) != 64
        or any(character not in "0123456789abcdef" for character in manifest_sha256)
        or image_count <= 0
    ):
        raise ValueError("manifest identity, checksum and positive image count are required")
    connection.execute(
        """
        INSERT INTO manifests (manifest_id, manifest_sha256, image_count)
        VALUES (%s, %s, %s)
        ON CONFLICT (manifest_id) DO NOTHING
        """,
        (manifest_id, manifest_sha256, image_count),
    )
    stored = connection.execute(
        "SELECT manifest_sha256, image_count FROM manifests WHERE manifest_id = %s",
        (manifest_id,),
    ).fetchone()
    if stored != (manifest_sha256, image_count):
        raise ValueError("manifest content changed under an existing manifest ID")


def persist_fit(connection: Connection, fit: MinMaxFit) -> None:
    connection.execute(
        """
        INSERT INTO normalization_fits (
            fit_id, feature_profile_id, fit_manifest_id, minimum, maximum,
            valid_counts, active_dimensions, clip_out_of_range
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (fit_id) DO NOTHING
        """,
        (
            fit.fit_id,
            fit.feature_profile_id,
            fit.fit_manifest_id,
            fit.minimum.tolist(),
            fit.maximum.tolist(),
            fit.valid_counts.tolist(),
            fit.active.tolist(),
            fit.clip_out_of_range,
        ),
    )
    stored = connection.execute(
        """
        SELECT feature_profile_id, fit_manifest_id, minimum, maximum,
               valid_counts, active_dimensions, clip_out_of_range
        FROM normalization_fits WHERE fit_id = %s
        """,
        (fit.fit_id,),
    ).fetchone()
    expected = (
        fit.feature_profile_id,
        fit.fit_manifest_id,
        fit.minimum.tolist(),
        fit.maximum.tolist(),
        fit.valid_counts.tolist(),
        fit.active.tolist(),
        fit.clip_out_of_range,
    )
    if stored != expected:
        raise ValueError("stored normalization fit does not match its identity")


def existing_manifest_fit(connection: Connection, manifest_id: str, profile_id: str) -> set[str]:
    rows = connection.execute(
        """
        SELECT DISTINCT fit_id FROM feature_observations
        WHERE manifest_id = %s AND profile_id = %s
        """,
        (manifest_id, profile_id),
    ).fetchall()
    return {row[0] for row in rows}


def persist_image(
    connection: Connection,
    *,
    manifest_id: str,
    image_id: str,
    source_path: str,
    source_sha256: str,
    standardized_sha256: str,
    split: str,
) -> None:
    connection.execute(
        """
        INSERT INTO image_assets
            (image_id, source_sha256, standardized_sha256, width, height)
        VALUES (%s, %s, %s, 768, 1024)
        ON CONFLICT (image_id) DO NOTHING
        """,
        (image_id, source_sha256, standardized_sha256),
    )
    asset = connection.execute(
        """
        SELECT source_sha256, standardized_sha256, width, height
        FROM image_assets WHERE image_id = %s
        """,
        (image_id,),
    ).fetchone()
    if asset != (source_sha256, standardized_sha256, 768, 1024):
        raise ValueError(f"image identity or checksums changed for {image_id!r}")

    connection.execute(
        """
        INSERT INTO manifest_images (manifest_id, image_id, local_path, split)
        VALUES (%s, %s, %s, %s)
        ON CONFLICT (manifest_id, image_id) DO NOTHING
        """,
        (manifest_id, image_id, source_path, split),
    )
    manifest_image = connection.execute(
        """
        SELECT split FROM manifest_images
        WHERE manifest_id = %s AND image_id = %s
        """,
        (manifest_id, image_id),
    ).fetchone()
    if manifest_image != (split,):
        raise ValueError(f"manifest split changed on replay for {image_id!r}")
    connection.execute(
        """
        UPDATE manifest_images SET local_path = %s
        WHERE manifest_id = %s AND image_id = %s
        """,
        (source_path, manifest_id, image_id),
    )


def persist_observation(
    connection: Connection,
    *,
    manifest_id: str,
    image_id: str,
    profile: ExtractionProfile,
    fit: MinMaxFit,
    extraction: FeatureExtractionResult,
    normalized: NormalizedFeatures,
) -> None:
    register_vector(connection)
    if extraction.profile is None or extraction.profile.identity != profile.identity:
        raise ValueError("extraction profile does not match the persisted profile")
    if normalized.fit_id != fit.fit_id or fit.feature_profile_id != profile.identity:
        raise ValueError("normalization result does not match the profile and fit")

    values = np.where(extraction.valid, extraction.values, 0.0).astype(np.float64)
    normalized_values = np.where(normalized.valid, normalized.values, 0.0).astype(np.float64)
    groups = {
        group.value: {
            "values": values[positions].tolist(),
            "valid": extraction.valid[positions].tolist(),
        }
        for group, positions in FEATURE_GROUP_SLICES.items()
    }
    states = {
        group.value: {
            "status": state.status.value,
            "confidence": state.confidence,
            "version": (
                {
                    "algorithm": state.version.algorithm,
                    "revision": state.version.revision,
                    "config_version": state.version.config_version,
                }
                if state.version is not None
                else None
            ),
        }
        for group, state in extraction.components.items()
    }
    diagnostics = _json_value(extraction.diagnostics)
    connection.execute(
        """
        INSERT INTO feature_observations (
            manifest_id, image_id, profile_id, fit_id, raw_values,
            normalized_values, validity, group_values, component_states, diagnostics
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (manifest_id, image_id, profile_id) DO NOTHING
        """,
        (
            manifest_id,
            image_id,
            profile.identity,
            fit.fit_id,
            Vector(values.tolist()),
            Vector(normalized_values.tolist()),
            extraction.valid.tolist(),
            Jsonb(groups),
            Jsonb(states),
            Jsonb(diagnostics),
        ),
    )
    stored = connection.execute(
        """
        SELECT fit_id, raw_values, normalized_values, validity, group_values,
               component_states, diagnostics
        FROM feature_observations
        WHERE manifest_id = %s AND image_id = %s AND profile_id = %s
        """,
        (manifest_id, image_id, profile.identity),
    ).fetchone()
    matches = (
        stored is not None
        and stored[0] == fit.fit_id
        and np.array_equal(stored[1].to_numpy(), values.astype(np.float32))
        and np.array_equal(stored[2].to_numpy(), normalized_values.astype(np.float32))
        and stored[3] == extraction.valid.tolist()
        and stored[4] == groups
        and stored[5] == states
        and stored[6] == diagnostics
    )
    if not matches:
        raise ValueError(f"observation replay differs from persisted result for {image_id!r}")


def load_fit(connection: Connection, fit_id: str) -> MinMaxFit:
    row = connection.execute(
        """
        SELECT minimum, maximum, valid_counts, active_dimensions,
               feature_profile_id, fit_manifest_id, clip_out_of_range
        FROM normalization_fits WHERE fit_id = %s
        """,
        (fit_id,),
    ).fetchone()
    if row is None:
        raise KeyError(f"normalization fit not found: {fit_id}")
    fit = MinMaxFit(
        np.asarray(row[0], dtype=np.float64),
        np.asarray(row[1], dtype=np.float64),
        np.asarray(row[2], dtype=np.int64),
        np.asarray(row[3], dtype=bool),
        row[4],
        row[5],
        row[6],
    )
    if fit.fit_id != fit_id:
        raise ValueError("stored normalization fit identity is inconsistent")
    return fit


def _json_value(value: object) -> object:
    if isinstance(value, np.ndarray):
        return _json_value(value.tolist())
    if isinstance(value, np.generic):
        return _json_value(value.item())
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_value(item) for item in value]
    if isinstance(value, float) and not isfinite(value):
        raise ValueError("diagnostics cannot contain non-finite numbers")
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TypeError(f"unsupported JSON diagnostic value: {type(value).__name__}")
