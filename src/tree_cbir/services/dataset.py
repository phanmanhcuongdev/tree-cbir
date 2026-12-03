"""Synthetic-first gallery batch preparation and transactional persistence."""

import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import numpy as np
from psycopg import Connection

from tree_cbir.database import (
    apply_migrations,
    existing_manifest_fit,
    persist_fit,
    persist_image,
    persist_manifest,
    persist_observation,
    persist_profile,
)
from tree_cbir.models import ExtractionProfile, FeatureExtractionResult
from tree_cbir.normalization import (
    MinMaxFit,
    NormalizedFeatures,
    fit_minmax,
    normalize_features,
)

_SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class DatasetImage:
    image_id: str
    source_path: Path
    source_sha256: str
    standardized_sha256: str
    split: str = "gallery"

    def __post_init__(self) -> None:
        if not self.image_id.strip() or not str(self.source_path).strip():
            raise ValueError("image_id and source_path must be nonempty")
        if not _SHA256.fullmatch(self.source_sha256) or not _SHA256.fullmatch(
            self.standardized_sha256
        ):
            raise ValueError("source and standardized SHA-256 values must be lowercase hex")
        if self.split != "gallery":
            raise ValueError("gallery fitting accepts only gallery split records")


@dataclass(frozen=True)
class PreparedObservation:
    image: DatasetImage
    extraction: FeatureExtractionResult
    normalized: NormalizedFeatures


@dataclass(frozen=True)
class PreparedGalleryBatch:
    manifest_id: str
    manifest_sha256: str
    profile: ExtractionProfile
    fit: MinMaxFit
    observations: tuple[PreparedObservation, ...]


def prepare_gallery_batch(
    images: Iterable[DatasetImage],
    *,
    manifest_id: str,
    profile: ExtractionProfile,
    extract: Callable[[DatasetImage], FeatureExtractionResult],
    clip_out_of_range: bool = True,
) -> PreparedGalleryBatch:
    """Extract synthetic or local gallery records and fit only this gallery batch."""
    records = tuple(images)
    if not manifest_id.strip() or not records:
        raise ValueError("manifest_id and at least one gallery image are required")
    image_ids = [record.image_id for record in records]
    if len(set(image_ids)) != len(image_ids):
        raise ValueError("gallery batch contains duplicate image IDs")
    manifest_payload = [
        {
            "image_id": image.image_id,
            "source_sha256": image.source_sha256,
            "standardized_sha256": image.standardized_sha256,
            "split": image.split,
        }
        for image in sorted(records, key=lambda record: record.image_id)
    ]
    manifest_sha256 = sha256(
        json.dumps(manifest_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    extractions = tuple(extract(record) for record in records)
    for extraction in extractions:
        if extraction.profile is None or extraction.profile.identity != profile.identity:
            raise ValueError("extracted result has a missing or incompatible profile")
    values = np.stack([extraction.values for extraction in extractions], axis=0).astype(
        np.float64, copy=False
    )
    validity = np.stack([extraction.valid for extraction in extractions], axis=0).astype(
        np.bool_, copy=False
    )
    fit = fit_minmax(
        values,
        validity,
        feature_profile_id=profile.identity,
        fit_manifest_id=manifest_id,
        clip_out_of_range=clip_out_of_range,
    )
    observations = tuple(
        PreparedObservation(
            image,
            extraction,
            normalize_features(
                extraction.values,
                extraction.valid,
                fit=fit,
                feature_profile_id=profile.identity,
            ),
        )
        for image, extraction in zip(records, extractions, strict=True)
    )
    return PreparedGalleryBatch(
        manifest_id,
        manifest_sha256,
        profile,
        fit,
        observations,
    )


def persist_gallery_batch(connection: Connection, batch: PreparedGalleryBatch) -> MinMaxFit:
    """Persist a fit and every image atomically; identical replay is idempotent."""
    apply_migrations(connection)
    with connection.transaction():
        persist_profile(connection, batch.profile)
        persist_manifest(
            connection,
            batch.manifest_id,
            batch.manifest_sha256,
            len(batch.observations),
        )
        old_fit_ids = existing_manifest_fit(connection, batch.manifest_id, batch.profile.identity)
        if old_fit_ids and old_fit_ids != {batch.fit.fit_id}:
            raise ValueError(
                "manifest/profile already uses a different fit; publish a new manifest revision"
            )
        persist_fit(connection, batch.fit)
        for observation in batch.observations:
            image = observation.image
            persist_image(
                connection,
                manifest_id=batch.manifest_id,
                image_id=image.image_id,
                source_path=str(image.source_path),
                source_sha256=image.source_sha256,
                standardized_sha256=image.standardized_sha256,
                split=image.split,
            )
            persist_observation(
                connection,
                manifest_id=batch.manifest_id,
                image_id=image.image_id,
                profile=batch.profile,
                fit=batch.fit,
                extraction=observation.extraction,
                normalized=observation.normalized,
            )
    return batch.fit


def normalize_query(extraction: FeatureExtractionResult, fit: MinMaxFit) -> NormalizedFeatures:
    """Apply the saved gallery fit without refitting on query data."""
    if extraction.profile is None:
        raise ValueError("query extraction requires a pinned profile")
    return normalize_features(
        extraction.values,
        extraction.valid,
        fit=fit,
        feature_profile_id=extraction.profile.identity,
    )
