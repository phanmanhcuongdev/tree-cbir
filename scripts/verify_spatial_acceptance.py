"""Exercise the locked 108D implementation, real PostgreSQL and Streamlit."""

import csv
import json
import os
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter, strftime

import numpy as np
import psycopg
from PIL import Image
from streamlit.testing.v1 import AppTest

from tree_cbir.features.crown_structure import FEATURE_NAMES, extract_structure
from tree_cbir.redesign_database import PROFILE, publish_gallery
from tree_cbir.services.structure_retrieval import StructureGallery, load_structure_gallery
from tree_cbir.structure_analysis import _cell_rows, as_csv, gradient_images, vector_rows

ROOT = Path(__file__).resolve().parents[1]
REDESIGN = ROOT.parent / "redesign"
IMAGES = ROOT.parent.parent / "data" / "standardized"


def write_json(path, value):
    path.write_text(
        json.dumps(value, allow_nan=False, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def exact_rows(trace, gallery):
    """Independent scalar reference using only the PostgreSQL float32 operands."""
    if trace["status"] != "ok":
        assert not trace["matches"]
        return []
    query = trace["query_at_database_precision"]
    calculated = []
    for observation in gallery.observations:
        if not observation.usable:
            continue
        candidate = observation.descriptor.tolist()
        cells = []
        for offset in range(0, len(query), 9):
            tv = sum(abs(query[i] - candidate[i]) for i in range(offset, offset + 8)) / 2
            energy = abs(query[offset + 8] - candidate[offset + 8])
            cells.append({"tv": tv, "energy": energy, "cost": (4 * tv + energy) / 5})
        distance = sum(cell["cost"] for cell in cells) / 12
        calculated.append((distance, observation.image.image_id, cells))
    best = sorted(calculated)[:5]
    assert [item[1] for item in best] == [match["image_id"] for match in trace["matches"]]
    for (distance, _, cells), match in zip(best, trace["matches"], strict=True):
        for key, values in (
            ("orientation_tv", [c["tv"] for c in cells]),
            ("energy_l1", [c["energy"] for c in cells]),
            ("weighted_cell_distances", [c["cost"] for c in cells]),
            ("distance", distance),
            ("score", min(1.0, max(0.0, 1 - distance))),
        ):
            np.testing.assert_allclose(match[key], values, rtol=0, atol=1e-14)
    return [{"image_id": name, "distance": d, "cells": cells} for d, name, cells in best]


def verify_snapshot(gallery, dsn, gallery_id):
    manifest_path = ROOT / "outputs/preprocessing/standardization/standardization_manifest.csv"
    with manifest_path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    by_id = {row["standardized_path"]: row for row in rows}
    assert len(by_id) == len(rows) == 507
    for name, row in by_id.items():
        assert row["validation_status"] == "PASS"
        assert sha256((IMAGES / name).read_bytes()).hexdigest() == row["output_sha256"]
    records = {item.image.image_id: item for item in gallery.observations}
    assert len(records) == 505 and set(by_id) - records.keys() == {"103.jpg", "113.jpg"}
    for name, item in records.items():
        row = by_id[name]
        assert item.image.standardized_sha256 == row["output_sha256"]
        assert item.image.source_sha256 == row["source_sha256"]
        assert (
            item.usable and item.descriptor.shape == (108,) and np.isfinite(item.descriptor).all()
        )
    with psycopg.connect(dsn) as connection, connection.transaction(force_rollback=True):
        versions = connection.execute(
            "SELECT current_setting('server_version'), extversion "
            "FROM pg_extension WHERE extname='vector'"
        ).fetchone()
        migration = connection.execute(
            "SELECT version, checksum FROM tree_cbir_redesign.migration ORDER BY version"
        ).fetchall()
        started = perf_counter()
        assert (
            publish_gallery(connection, gallery_id, gallery.observations) == gallery.manifest_digest
        )
        replay_seconds = perf_counter() - started
    return {
        "manifest_count": 507,
        "postgres_rows": 505,
        "finite_and_usable": 505,
        "profile": PROFILE,
        "postgres_pgvector": versions,
        "migrations": migration,
        "manifest_digest": gallery.manifest_digest,
        "rollback_scoped_replay_seconds": replay_seconds,
    }


def test_ui(first, second, white, bad):
    page = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    records = {}
    for name, source in (
        ("103.jpg", first),
        ("113.jpg", second),
        ("flat.png", white),
        ("bad.jpg", bad),
    ):
        page.file_uploader[0].upload(
            name, source, "image/png" if name.endswith(".png") else "image/jpeg"
        )
        page.run()
        assert "structure_result" not in page.session_state
        started = perf_counter()
        page.button[0].click().run()
        elapsed = perf_counter() - started
        if name == "bad.jpg":
            assert page.error and "structure_result" not in page.session_state
            records[name] = {"status": "invalid_upload", "apptest_seconds": elapsed}
            continue
        assert not page.exception and not page.error, list(page.exception) + list(page.error)
        _, trace = page.session_state["structure_result"]
        records[name] = {"status": trace["status"], "apptest_seconds": elapsed}
        if trace["status"] != "ok":
            assert page.warning
            continue
        if not page.toggle[0].value:
            page.toggle[0].set_value(True).run()
        started = perf_counter()
        target = next(item for item in page.selectbox if item.label == "Ảnh kết quả để so sánh")
        target.select(trace["matches"][1]["image_id"]).run()
        assert not page.exception and not page.error, list(page.exception) + list(page.error)
        frames = [item.value for item in page.dataframe]
        assert [len(frame) for frame in frames] == [108, 108, 12, 12]
        np.testing.assert_array_equal(
            frames[0]["Chuẩn hóa (float32)"], trace["query_at_database_precision"]
        )
        np.testing.assert_array_equal(
            frames[1]["Ứng viên (PostgreSQL)"], trace["matches"][1]["descriptor"]
        )
        np.testing.assert_allclose(
            frames[2]["Đóng góp vào D"].sum(), trace["matches"][1]["distance"], atol=1e-14, rtol=0
        )
        assert len(page.get("download_button")) == 3
        records[name]["analysis_apptest_seconds"] = perf_counter() - started
        records[name]["selected"] = trace["matches"][1]["image_id"]
    return records


def fixture(size, color, image_format):
    target = BytesIO()
    Image.new("RGB", size, color).save(target, image_format)
    return target.getvalue()


def main():
    dsn, gallery_id = os.environ["DATABASE_URL"], os.environ["TREE_CBIR_STRUCTURE_GALLERY"]
    folder = REDESIGN / "acceptance" / strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    cold = {}
    gallery = load_structure_gallery(dsn, gallery_id, timings=cold)
    cold["warm_runs"] = []
    report = verify_snapshot(gallery, dsn, gallery_id)
    loaded_again = load_structure_gallery(dsn, gallery_id)
    assert loaded_again.manifest_digest == gallery.manifest_digest
    names = ("103.jpg", "113.jpg")
    first, second = ((IMAGES / name).read_bytes() for name in names)
    transformed = BytesIO()
    with Image.open(BytesIO(first)) as source:
        source.resize((240, 180)).save(transformed, "JPEG", quality=22)
    flat = fixture((420, 280), "white", "PNG")
    corrupt = b"invalid JPEG"
    cases = [
        (names[0], first, "ok"),
        (names[1], second, "ok"),
        ("resized-low-quality.jpg", transformed.getvalue(), "ok"),
        ("flat.png", flat, "insufficient_structure"),
        ("indexed.jpg", (IMAGES / "105.jpg").read_bytes(), "already_indexed"),
    ]
    for name, source, expected in cases:
        evidence = {}
        rgb, trace = gallery.search(source, evidence=evidence)
        assert trace["status"] == expected
        if expected == "ok":
            assert (
                trace["compared_count"] == 505
                and len({m["image_id"] for m in trace["matches"]}) == 5
            )
        trace["independent_exact"] = exact_rows(trace, gallery)
        assert loaded_again.search(source)[1]["matches"] == trace["matches"]
        case_dir = folder / Path(name).stem
        case_dir.mkdir()
        write_json(case_dir / "trace.json", trace)
        if name in names:
            old = json.loads(
                (REDESIGN / "queries-verified" / Path(name).stem / "trace.json").read_text()
            )
            assert trace["matches"] == old["matches"]
            for index, (label, image) in enumerate(gradient_images(evidence).items()):
                (Image.fromarray(image) if isinstance(image, np.ndarray) else image).save(
                    case_dir / f"gradient-display-{index}.png"
                )
            Image.fromarray(rgb).save(case_dir / "standardized.png")
            Image.fromarray(evidence["resized"]).save(case_dir / "rgb-96x128.png")
            np.savez_compressed(
                case_dir / "gradient-arrays.npz",
                magnitude=evidence["magnitude"],
                angle_bins=evidence["orientation_bins"],
                smoothed=evidence["smoothed"],
                edge=evidence["normalized_edge"],
            )
            first_match, second_match, *_ = trace["matches"]
            start = perf_counter()
            a = vector_rows(
                trace["query_at_database_precision"],
                raw=trace["raw"],
                usable=trace["query_usable"],
                candidate=first_match["descriptor"],
            )
            (case_dir / "vector-108.csv").write_bytes(as_csv(a))
            (case_dir / "compare-top-two.csv").write_bytes(
                as_csv(_cell_rows(first_match, second_match))
            )
            write_json(
                case_dir / "histograms.json",
                {
                    "centers_degrees": (np.arange(8) * 22.5).tolist(),
                    "cells_by_row_and_column": [
                        {
                            "query_bins": trace["query_at_database_precision"][i : i + 8],
                            "query_edge_energy": trace["query_at_database_precision"][i + 8],
                            "candidate_bins": first_match["descriptor"][i : i + 8],
                            "candidate_edge_energy": first_match["descriptor"][i + 8],
                        }
                        for i in range(0, len(FEATURE_NAMES), 9)
                    ],
                },
            )
            cold[f"explanation_export_seconds_{name}"] = perf_counter() - start
            for match in trace["matches"]:
                _, candidate_rgb, candidate_evidence = gallery.image_evidence(
                    match["image_id"], originals=os.getenv("TREE_CBIR_ORIGINALS")
                )
                if os.getenv("TREE_CBIR_ORIGINALS"):
                    assert candidate_evidence["verified_original"]
                np.testing.assert_array_equal(
                    extract_structure(candidate_rgb).vector.astype(np.float32), match["descriptor"]
                )
    for payload in (corrupt, fixture((32, 32), "white", "BMP")):
        try:
            gallery.search(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid upload was accepted")
    split = json.loads((REDESIGN / "survey/split.json").read_text())
    roles = {"judged_gallery", "assessment_queries"}
    assert roles <= split.keys(), split.keys()
    with (REDESIGN / "survey/development-labels.csv").open(encoding="utf-8", newline="") as handle:
        labels = {row["image_id"]: row["form"] for row in csv.DictReader(handle)}
    judged_ids = {name for name in split["judged_gallery"] if labels[name] != "?"}
    assert len(judged_ids) == 51
    judged = StructureGallery(
        "read-only-evaluation-subset",
        tuple(o for o in gallery.observations if o.image.image_id in judged_ids),
    )
    report["evaluation_queries"] = {}
    for name in split["assessment_queries"]:
        _, trace = judged.search((IMAGES / name).read_bytes())
        assert trace["status"] == "ok"
        report["evaluation_queries"][name] = exact_rows(trace, judged)
    for _ in range(10):
        _, trace = gallery.search(first, evidence={})
        fields = (
            "preprocessing_seconds",
            "descriptor_seconds",
            "normalization_seconds",
            "rank_seconds",
            "response_seconds",
        )
        cold["warm_runs"].append({key: trace[key] for key in fields})
    cold["warm_median_p90_seconds"] = {
        key: np.percentile([timing[key] for timing in cold["warm_runs"]], [50, 90]).tolist()
        for key in fields
    }
    write_json(folder / "benchmark.json", cold)
    write_json(folder / "database-and-evaluation.json", report)
    write_json(folder / "streamlit-apptest.json", test_ui(first, second, flat, corrupt))
    print(folder)


if __name__ == "__main__":
    main()
