"""Real PostgreSQL snapshot, compatible ranking and per-cell score traces."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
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

    def image_evidence(self, image_id, *, originals=None):
        """Reproduce intermediate images from the verified ingested file."""
        source = self.image_bytes(image_id)
        evidence = {}
        rgb = preprocess_image(source, evidence=evidence).rgb
        feature = extract_structure(rgb, evidence=evidence)
        stored = self._by_id[image_id]
        if not np.array_equal(feature.vector.astype(np.float32), stored.descriptor):
            raise ValueError("candidate descriptor does not reproduce the stored vector")
        if originals is not None:
            original_path = Path(originals) / stored.image.source_path.name
            if original_path.is_file():
                original = original_path.read_bytes()
                if sha256(original).hexdigest() == stored.image.source_sha256:
                    reference = {}
                    preprocess_image(original, evidence=reference)
                    evidence.update(reference, verified_original=True)
                    source = original
        return source, rgb, evidence

    def search(self, source: bytes, *, evidence=None):
        start = perf_counter()
        image = preprocess_image(source, evidence=evidence, formats={"JPEG", "PNG"})
        preprocessed = perf_counter()
        feature = extract_structure(image.rgb, evidence=evidence)
        extracted = perf_counter()
        query = feature.vector.astype(np.float32).astype(np.float64)
        trace = {
            "versions": dict(
                zip(("schema", "extractor", "normalization", "ranking"), PROFILE, strict=True)
            ),
            "gallery_manifest_sha256": self.manifest_digest,
            "query_sha256": sha256(source).hexdigest(),
            "query": dict(zip(FEATURE_NAMES, feature.vector.tolist(), strict=True)),
            "input_checks": feature.diagnostics,
            "query_usable": feature.usable,
            "extraction_seconds": extracted - start,
            "preprocessing_seconds": preprocessed - start,
            "descriptor_seconds": extracted - preprocessed,
            "rank_seconds": 0.0,
            "candidate_count": len(self._candidates),
            "gallery_count": len(self.observations),
            "rejected_low_signal": [o.image.image_id for o in self.observations if not o.usable],
            "compared_count": 0,
            "query_at_database_precision": query.tolist(),
            "matches": [],
        }
        if trace["query_sha256"] in self._hashes:
            trace["status"] = "already_indexed"
        elif not feature.usable:
            trace["status"] = "insufficient_structure"
        else:
            rank_start = perf_counter()
            # Use the same projection as pgvector. Accumulate distances in float64.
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
            trace["compared_count"] = len(self._candidates)
            trace["rank_seconds"] = perf_counter() - rank_start
            trace["status"] = "ok" if len(order) >= 5 else "insufficient_candidates"
        trace["response_seconds"] = perf_counter() - start
        if evidence is not None:
            trace["normalization_seconds"] = evidence["normalization_seconds"]
            trace["raw"] = evidence["raw"]
            trace["contrast_scale"] = evidence["contrast_scale"]
            trace["input_image"] = {
                key: evidence[key] for key in ("original_size", "original_format", "oriented_size")
            }
        return image.rgb, trace


def load_structure_gallery(dsn, gallery_id, *, timings=None):
    start = perf_counter()
    with psycopg.connect(dsn) as connection:
        connected = perf_counter()
        with connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            digest, observations = read_gallery(connection, gallery_id)
    gallery = StructureGallery(digest, observations)
    if timings is not None:
        timings["connection_seconds"] = connected - start
        timings["gallery_load_seconds"] = perf_counter() - connected
    return gallery
