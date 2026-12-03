"""Extract verified P02 images, resume from raw checkpoints, and preset a frozen gallery."""

import argparse
import csv
import json
import os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from functools import partial
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import psycopg

from tree_cbir.config import FEATURE_IDS
from tree_cbir.database import _json_value
from tree_cbir.models import (
    AlgorithmVersion,
    ComponentState,
    FeatureExtractionResult,
    FeatureGroup,
    SegmentationStatus,
)
from tree_cbir.services.dataset import DatasetImage, persist_gallery_batch, prepare_gallery_batch
from tree_cbir.services.integration_profile import extract_integration_image, integration_profile


def write_json(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


def read_manifest(path, image_dir):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    records = {}
    for row in rows:
        name = row["standardized_path"]
        if row["validation_status"] != "PASS" or row["output_dimensions"] != "768x1024":
            raise ValueError(f"P02 record failed verification: {name}")
        if not name or "/" in name or "\\" in name or name in {".", ".."} or name in records:
            raise ValueError("expected unique P02 image basenames")
        records[name] = DatasetImage(
            name, image_dir / name, row["source_sha256"], row["output_sha256"]
        )
    return records


def load_or_extract(image, profile, registrations, cache):
    source = image.source_path.read_bytes()
    if sha256(source).hexdigest() != image.standardized_sha256:
        raise ValueError("standardized image checksum mismatch")
    key = {
        "profile": profile.identity,
        "image_id": image.image_id,
        "source_sha256": image.source_sha256,
        "standardized_sha256": image.standardized_sha256,
    }
    target = cache / f"{sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()}.json"
    if target.exists():
        row = json.loads(target.read_text(encoding="utf-8"))
        if row["key"] != key:
            raise ValueError("raw cache provenance mismatch")
    else:
        started = perf_counter()
        extracted = extract_integration_image(
            source, image_id=image.image_id, profile=profile, registrations=registrations
        )
        row = {
            "key": key,
            "raw": extracted.values.tolist(),
            "valid": extracted.valid.tolist(),
            "components": {
                group.value: asdict(state) for group, state in extracted.components.items()
            },
            "diagnostics": _json_value(extracted.diagnostics),
            "seconds": perf_counter() - started,
        }
        write_json(target, row)
    return row


def checkpoint_result(row, profile):
    states = {
        FeatureGroup(group): ComponentState(
            SegmentationStatus(state["status"]),
            state["confidence"],
            AlgorithmVersion(**state["version"]) if state["version"] else None,
        )
        for group, state in row["components"].items()
    }
    if set(states) != set(profile.component_versions) or any(
        state.version != profile.component_versions[group]
        or state.status in (SegmentationStatus.FAILED, SegmentationStatus.UNAVAILABLE)
        for group, state in states.items()
    ):
        raise RuntimeError("component failure or incompatible pin; inspect raw checkpoint")
    return FeatureExtractionResult(
        np.array(row["raw"], dtype=np.float64),
        np.array(row["valid"], dtype=bool),
        components=states,
        diagnostics=row["diagnostics"],
        profile=profile,
    )


def extract_worker(image, *, cache, workers):
    if workers > 1:
        cv2.setNumThreads(1)
    profile, registrations = integration_profile()
    try:
        row = load_or_extract(image, profile, registrations, cache)
        checkpoint_result(row, profile)
    except (OSError, ValueError, RuntimeError) as error:
        return image.image_id, None, str(error)
    return image.image_id, row, None


def run_extraction(images, *, cache, workers):
    extract = partial(extract_worker, cache=cache, workers=workers)
    if workers == 1:
        yield from map(extract, images)
        return
    with ProcessPoolExecutor(max_workers=workers) as pool:
        yield from pool.map(extract, images)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--image-dir", type=Path, required=True)
    parser.add_argument("--gallery-id", required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--ids", nargs="+", help="Explicit development subset of P02 IDs")
    parser.add_argument("--exclude", nargs="+", default=[], help="Query IDs excluded from gallery")
    parser.add_argument("--extract-only", action="store_true")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.report.exists():
        parser.error("report already exists; use a new path for this run")
    if args.workers < 1:
        parser.error("worker count must be positive")
    records = read_manifest(args.manifest, args.image_dir.resolve())
    ids = args.ids if args.ids is not None else list(records)
    if not set(ids + args.exclude) <= records.keys():
        parser.error("unknown image ID in selection")
    ids = [name for name in ids if name not in args.exclude]
    if not ids or len(ids) != len(set(ids)):
        parser.error("select a nonempty, unique set of image IDs")
    args.cache.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    profile, _ = integration_profile()
    extracted, rows, failed = {}, {}, {}
    seen_hashes = set()
    started = perf_counter()
    unique_images = []
    for name in ids:
        image = records[name]
        if image.standardized_sha256 in seen_hashes:
            failed[name] = "duplicate standardized SHA-256"
            continue
        seen_hashes.add(image.standardized_sha256)
        unique_images.append(image)
    for index, (name, row, error) in enumerate(
        run_extraction(unique_images, cache=args.cache, workers=args.workers), start=1
    ):
        if error is not None:
            failed[name] = error
        else:
            rows[name] = row
            extracted[name] = checkpoint_result(row, profile)
        if index <= 5 or index % 20 == 0 or index == len(unique_images):
            elapsed = perf_counter() - started
            print(f"{index}/{len(ids)}, {len(failed)} failed, {elapsed:.1f}s elapsed", flush=True)

    validity = np.array([row["valid"] for row in rows.values()], dtype=bool).reshape(-1, 38)
    times = [row["seconds"] for row in rows.values()]
    report = {
        "gallery_id": args.gallery_id,
        "catalog_count": len(records),
        "selected_count": len(ids),
        "excluded_query_ids": args.exclude,
        "profile": profile.identity,
        "components": {
            group.value: asdict(pin) for group, pin in profile.component_versions.items()
        },
        "failed": failed,
        "extracted": len(extracted),
        "nonempty_validity": int(validity.any(axis=1).sum()),
        "valid_counts": dict(zip(FEATURE_IDS, validity.sum(axis=0).tolist(), strict=True)),
        "states": {
            group.value: Counter(row["components"][group.value]["status"] for row in rows.values())
            for group in FeatureGroup
        },
        "median_extraction_seconds": float(np.median(times)) if times else None,
        "p90_extraction_seconds": float(np.percentile(times, 90)) if times else None,
        "elapsed_seconds": perf_counter() - started,
        "academic_eligibility": "unadjudicated",
        "published": False,
        "per_image": rows,
    }
    write_json(args.report, report)
    if failed or args.extract_only:
        return int(bool(failed))
    fit_started = perf_counter()
    batch = prepare_gallery_batch(
        (records[name] for name in ids),
        manifest_id=args.gallery_id,
        profile=profile,
        extract=lambda image: extracted[image.image_id],
    )
    report["fit_seconds"] = perf_counter() - fit_started
    write_started = perf_counter()
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        persist_gallery_batch(connection, batch)
    report.update(
        published=True,
        stored_count=len(batch.observations),
        fit_id=batch.fit.fit_id,
        manifest_sha256=batch.manifest_sha256,
        active=[name for name, active in zip(FEATURE_IDS, batch.fit.active, strict=True) if active],
        persist_seconds=perf_counter() - write_started,
    )
    write_json(args.report, report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
