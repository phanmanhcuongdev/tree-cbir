"""Verify the 507-image catalog and publish a new immutable gallery."""

import argparse
import csv
import json
import os
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np
import psycopg

from tree_cbir.features.crown_structure import extract_structure
from tree_cbir.preprocessing import preprocess_image
from tree_cbir.redesign_database import PROFILE, StructureObservation, publish_gallery
from tree_cbir.services.dataset import DatasetImage
from tree_cbir.services.structure_retrieval import load_structure_gallery


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("images", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--gallery", required=True)
    p.add_argument("--exclude", nargs="+", default=[])
    args = p.parse_args()
    if args.output.exists():
        p.error("choose a new evidence path")
    manifest = args.manifest.read_bytes()
    rows = list(csv.DictReader(manifest.decode("utf-8-sig").splitlines()))
    names = {r["standardized_path"] for r in rows}
    if len(rows) != 507 or len(names) != 507 or not set(args.exclude) <= names:
        p.error("expected the 507-image P02 catalog and known exclusions")
    root = args.images.resolve()
    results, failures, durations, observations = {}, {}, [], []
    start = perf_counter()
    for row in rows:
        name = row["standardized_path"]
        try:
            if not name or "/" in name or "\\" in name or row["validation_status"] != "PASS":
                raise ValueError("unsafe or unverified manifest record")
            image = DatasetImage(name, root / name, row["source_sha256"], row["output_sha256"])
            raw = image.source_path.read_bytes()
            if sha256(raw).hexdigest() != image.standardized_sha256:
                raise ValueError("standardized SHA-256 mismatch")
            tick = perf_counter()
            feature = extract_structure(preprocess_image(raw).rgb)
            duration = perf_counter() - tick
            if name in args.exclude:
                results[name] = {"split": "query", "usable": feature.usable, "seconds": duration}
            else:
                durations.append(duration)
                observations.append(
                    StructureObservation(image, feature.vector, feature.usable, feature.diagnostics)
                )
                results[name] = {"split": "gallery", "usable": feature.usable, "seconds": duration}
        except (OSError, ValueError, RuntimeError) as error:
            failures[name] = type(error).__name__
    extraction_seconds = perf_counter() - start
    report = {
        "profile": PROFILE,
        "catalog_sha256": sha256(manifest).hexdigest(),
        "catalog_count": len(rows),
        "excluded_query_ids": args.exclude,
        "extraction_seconds": extraction_seconds,
        "extraction_gallery_median_p90_s": np.percentile(durations, [50, 90]).tolist()
        if durations
        else None,
        "processed": len(results),
        "gallery_selected": len(observations),
        "usable": sum(o.usable for o in observations),
        "failures": failures,
        "images": results,
    }
    if failures:
        args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        raise SystemExit(
            "gallery withheld because some catalog files failed verification or extraction"
        )
    matrix = np.stack([o.descriptor for o in observations if o.usable])
    report["dimensions_with_empirical_range"] = int(np.count_nonzero(np.ptp(matrix, axis=0) > 1e-6))
    dsn = os.environ["DATABASE_URL"]
    with psycopg.connect(dsn) as connection:
        tick = perf_counter()
        digest = publish_gallery(connection, args.gallery, observations)
        report["publication_seconds"] = perf_counter() - tick
    tick = perf_counter()
    checked = load_structure_gallery(dsn, args.gallery)
    report["read_seconds"] = perf_counter() - tick
    if checked.manifest_digest != digest:
        raise RuntimeError("database snapshot checksum mismatch")
    with psycopg.connect(dsn) as connection:
        report["postgres"], report["pgvector"] = connection.execute(
            "SELECT version(), extversion FROM pg_extension WHERE extname='vector'"
        ).fetchone()
        report["observation_row_bytes"] = connection.execute(
            """
            SELECT sum(pg_column_size(o)) FROM tree_cbir_redesign.observation o
            WHERE gallery_id = %s
        """,
            (args.gallery,),
        ).fetchone()[0]
        exists = connection.execute("SELECT to_regclass('public.feature_observations')").fetchone()[
            0
        ]
        if exists is not None:
            report["baseline_gallery_rows_preserved"] = connection.execute(
                """
                SELECT count(*) FROM public.feature_observations
                WHERE manifest_id = %s
            """,
                ("final-integration-corpus-v1",),
            ).fetchone()[0]
    report.update(
        gallery_id=args.gallery, stored_and_read=len(checked.observations), manifest_sha256=digest
    )
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Published and read {len(checked.observations)}/{len(observations)} observations.")


if __name__ == "__main__":
    main()
