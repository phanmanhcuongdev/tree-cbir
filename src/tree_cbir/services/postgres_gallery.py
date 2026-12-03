"""Explicit PostgreSQL backend for the experimental real-image profile."""

import os
from math import fsum

import psycopg

from ..config import FEATURE_GROUP_SLICES
from ..normalization import normalize_features
from ..similarity import RankingProfile
from .dataset import read_gallery_batch
from .integration_profile import integration_profile
from .retrieval import backend_from_prepared_gallery

_PROPOSED_WEIGHTS = (0.35, 0.30, 0.15, 0.10, 0.10)


def experimental_backend(batch, registrations):
    """Retain the proposal thresholds and use relative weights over active groups."""
    weights = tuple(
        weight if batch.fit.active[positions].any() else 0.0
        for positions, weight in zip(FEATURE_GROUP_SLICES.values(), _PROPOSED_WEIGHTS, strict=True)
    )
    if not all(weights[:2]):
        raise ValueError("experimental ranking requires active trunk and canopy dimensions")
    total = fsum(weights)
    ranking = RankingProfile(
        "experimental-a22-a23-active-groups-v1",
        batch.profile.identity,
        batch.fit.fit_id,
        batch.fit.active,
        tuple(weight / total for weight in weights),
        0.50,
        0.45,
    )
    paths = {item.image.image_id: item.image.source_path for item in batch.observations}
    return backend_from_prepared_gallery(
        batch,
        registrations=registrations,
        ranking_profile=ranking,
        normalize_features=normalize_features,
        read_image=lambda image_id: paths[image_id].read_bytes(),
        expected_image_sha256={
            item.image.image_id: item.image.standardized_sha256 for item in batch.observations
        },
        expected_manifest_sha256=batch.manifest_sha256,
        allow_experimental=True,
    )


def create_backend():
    """Load the explicitly selected committed snapshot for Streamlit."""
    profile, registrations = integration_profile()
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        with connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            batch = read_gallery_batch(connection, os.environ["TREE_CBIR_GALLERY"], profile)
    return experimental_backend(batch, registrations)
