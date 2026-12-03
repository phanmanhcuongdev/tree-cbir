"""Real PostgreSQL snapshot, compatible ranking and per-cell score traces."""

from dataclasses import dataclass
from hashlib import sha256
from time import perf_counter

import numpy as np
import psycopg

from ..features.crown_structure import FEATURE_NAMES, cell_distances, extract_structure
from ..preprocessing import preprocess_image
from ..redesign_database import PROFILE, StructureObservation, read_gallery


@dataclass(frozen=True)
class StructureGallery:
    manifest_digest: str
    observations: tuple[StructureObservation, ...]

    def __post_init__(self):
        items = {o.image.image_id: o for o in self.observations}
        if not items or len(items) != len(self.observations):
            raise ValueError("nonempty gallery with unique IDs required")
        usable = [o for o in self.observations if o.usable]
        matrix = (
            np.stack([o.descriptor for o in usable])
            if usable
            else np.empty((0, len(FEATURE_NAMES)))
        )
        matrix = matrix.astype(np.float64)
        matrix.flags.writeable = False
        object.__setattr__(self, "_by_id", items)
        object.__setattr__(self, "_candidates", tuple(o.image.image_id for o in usable))
        object.__setattr__(self, "_vectors", matrix)
        hashes = {
            digest
            for o in self.observations
            for digest in (o.image.source_sha256, o.image.standardized_sha256)
        }
        object.__setattr__(self, "_hashes", hashes)

    def image_bytes(self, image_id):
        image = self._by_id[image_id].image
        source = image.source_path.read_bytes()
        if sha256(source).hexdigest() != image.standardized_sha256:
            raise ValueError("standardized gallery image has changed")
        return source

    def search(self, source: bytes):
        start = perf_counter()
        image = preprocess_image(source)
        feature = extract_structure(image.rgb)
        trace = {
            "versions": dict(
                zip(("schema", "extractor", "normalization", "ranking"), PROFILE, strict=True)
            ),
            "gallery_manifest_sha256": self.manifest_digest,
            "query_sha256": sha256(source).hexdigest(),
            "query": dict(zip(FEATURE_NAMES, feature.vector.tolist(), strict=True)),
            "input_checks": feature.diagnostics,
            "extraction_seconds": perf_counter() - start,
            "rank_seconds": 0.0,
            "candidate_count": len(self._candidates),
            "matches": [],
        }
        if trace["query_sha256"] in self._hashes:
            trace["status"] = "already_indexed"
        elif not feature.usable:
            trace["status"] = "insufficient_structure"
        else:
            rank_start = perf_counter()
            # Use the same projection as pgvector. Accumulate distances in float64.
            query = feature.vector.astype(np.float32).astype(np.float64)
            orientation, energy, combined = cell_distances(query, self._vectors)
            totals = combined.mean(axis=1)
            order = np.lexsort((np.asarray(self._candidates, dtype=str), totals))
            for i in order[:5]:
                trace["matches"].append(
                    {
                        "image_id": self._candidates[i],
                        "score": float(np.clip(1 - totals[i], 0, 1)),
                        "distance": float(totals[i]),
                        "orientation_tv": orientation[i].tolist(),
                        "energy_l1": energy[i].tolist(),
                        "weighted_cell_distances": combined[i].tolist(),
                        "descriptor": self._vectors[i].tolist(),
                    }
                )
            trace["query_at_database_precision"] = query.tolist()
            trace["rank_seconds"] = perf_counter() - rank_start
            trace["status"] = "ok" if len(order) >= 5 else "insufficient_candidates"
        trace["response_seconds"] = perf_counter() - start
        return image.rgb, trace


def load_structure_gallery(dsn, gallery_id):
    with psycopg.connect(dsn) as connection:
        with connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            digest, observations = read_gallery(connection, gallery_id)
    return StructureGallery(digest, observations)
