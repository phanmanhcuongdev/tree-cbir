"""Export reproducible query operands and PostgreSQL facts for a real gallery."""

import argparse
import json
import os
import platform
from dataclasses import asdict
from hashlib import sha256
from math import fsum, isclose
from pathlib import Path
from time import perf_counter

import psycopg
from PIL import Image
from streamlit.testing.v1 import AppTest

from tree_cbir.config import FEATURE_GROUP_SLICES, FEATURE_IDS
from tree_cbir.database import _json_value
from tree_cbir.services.dataset import read_gallery_batch
from tree_cbir.services.integration_profile import integration_profile
from tree_cbir.services.postgres_gallery import experimental_backend
from tree_cbir.services.retrieval import build_query_trace, retrieve
from tree_cbir.similarity import rank


def reference(query, gallery, profile):
    def distances(candidate):
        terms, coverage, compared = [], [], {}
        groups = zip(FEATURE_GROUP_SLICES.items(), profile.weights, strict=True)
        for (group, segment), weight in groups:
            active = [i for i in range(segment.start, segment.stop) if profile.active[i]]
            shared = [i for i in active if query.valid[i] and candidate.valid[i]]
            compared[group.value] = [FEATURE_IDS[i] for i in shared]
            if active:
                delta = fsum(
                    abs(float(query.normalized[i] - candidate.normalized[i])) for i in shared
                )
                terms.append(weight * (delta + len(active) - len(shared)) / len(active))
                coverage.append(weight * len(shared) / len(active))
        return max(0.0, 1 - fsum(terms)), fsum(coverage), compared

    _, query_coverage, compared = distances(query)
    if query_coverage < profile.min_query_coverage or not any(list(compared.values())[:2]):
        return [], {}
    ranked, evidence = [], {}
    for candidate in gallery:
        score, coverage, compared = distances(candidate)
        if coverage >= profile.min_pair_coverage and any(list(compared.values())[:2]):
            ranked.append((candidate.image_id, score))
            evidence[candidate.image_id] = compared
    return sorted(ranked, key=lambda item: (-item[1], item[0])), evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gallery")
    parser.add_argument("output", type=Path)
    parser.add_argument("queries", nargs="+", type=Path)
    parser.add_argument("--ui", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    profile, registrations = integration_profile()
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        with connection.transaction():
            connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            started = perf_counter()
            batch = read_gallery_batch(connection, args.gallery, profile)
            read_seconds = perf_counter() - started
            server, pgvector = connection.execute(
                "SELECT version(), extversion FROM pg_extension WHERE extname = 'vector'"
            ).fetchone()
            stats = connection.execute(
                """
                SELECT count(*), sum(pg_column_size(o))
                FROM feature_observations o WHERE manifest_id = %s AND profile_id = %s
                """,
                (args.gallery, profile.identity),
            ).fetchone()
            tables = connection.execute(
                """
                SELECT relname, pg_total_relation_size(oid)
                FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
                ORDER BY relname
                """
            ).fetchall()
    fit = batch.fit
    database = {
        "gallery": args.gallery,
        "manifest_sha256": batch.manifest_sha256,
        "profile": profile.identity,
        "components": {
            group.value: asdict(pin) for group, pin in profile.component_versions.items()
        },
        "postgres": server,
        "pgvector": pgvector,
        "read_seconds": read_seconds,
        "read_count": len(batch.observations),
        "observation_count_and_row_bytes": stats,
        "database_relation_bytes_including_other_runs": dict(tables),
        "fit": _json_value(asdict(fit)),
        "host": {"platform": platform.platform(), "cpu_count": os.cpu_count()},
    }
    (args.output / "database.json").write_text(json.dumps(database, indent=2), encoding="utf-8")
    backend = experimental_backend(batch, registrations)
    database["retrieval_eligible_by_self_comparison"] = sum(
        bool(reference(candidate, [candidate], backend.profile)[0]) for candidate in backend.records
    )
    database["ranking_profile"] = backend.profile.profile_id
    database["ranking_weights"] = dict(
        zip(FEATURE_GROUP_SLICES, backend.profile.weights, strict=True)
    )
    (args.output / "database.json").write_text(json.dumps(database, indent=2), encoding="utf-8")
    observations = {item.image.image_id: item for item in batch.observations}
    for path in args.queries:
        source = path.read_bytes()
        digest = sha256(source).hexdigest()
        if any(
            digest in (item.image.source_sha256, item.image.standardized_sha256)
            for item in batch.observations
        ):
            raise ValueError("query bytes already represented in gallery")
        out = args.output / path.stem
        out.mkdir()
        (out / f"original{path.suffix}").write_bytes(source)
        started = perf_counter()
        rgb, query, result = retrieve(
            source, extract=backend.query, gallery=backend.records, profile=backend.profile
        )
        elapsed = perf_counter() - started
        ranking_start = perf_counter()
        assert rank(query.record, backend.records, backend.profile) == result
        rank_seconds = perf_counter() - ranking_start
        expected, compared = reference(query.record, backend.records, backend.profile)
        assert len(expected) == result.eligible_count
        assert [item.image_id for item in result.matches] == [name for name, _ in expected[:5]]
        assert all(
            isclose(item.score, score, rel_tol=0, abs_tol=1e-12)
            for item, (_, score) in zip(result.matches, expected[:5], strict=True)
        )
        Image.fromarray(rgb).save(out / "standardized.png")
        for name, mask in query.masks.items():
            Image.fromarray(mask.astype("uint8") * 255).save(out / f"{name}.png")
        trace = build_query_trace(query, result, backend.profile)
        trace.update(
            feature_ids=FEATURE_IDS,
            source_sha256=digest,
            seconds=elapsed,
            ranking_seconds=rank_seconds,
            query_diagnostics=_json_value(query.diagnostics),
            independent_exact_reference=expected,
            relevance_status="unjudged development query",
        )
        trace["candidates"] = {}
        for match in result.matches:
            item = observations[match.image_id]
            trace["candidates"][match.image_id] = {
                "raw": item.extraction.values.tolist(),
                "normalized": item.normalized.values.tolist(),
                "valid": item.extraction.valid.tolist(),
                "compared": compared[match.image_id],
            }
            (out / match.image_id).write_bytes(backend.image_bytes(match.image_id))
        if args.ui:
            os.environ["TREE_CBIR_BACKEND"] = "tree_cbir.services.postgres_gallery:create_backend"
            os.environ["TREE_CBIR_GALLERY"] = args.gallery
            app = Path(__file__).resolve().parents[1] / "app.py"
            ui = AppTest.from_file(str(app), default_timeout=45).run()
            ui.radio[0].set_value("Kho ảnh thật").run()
            ui.file_uploader[0].upload(path.name, source, "image/jpeg")
            ui.button[0].click().run()
            assert not ui.exception, list(ui.exception)
            assert not ui.error, list(ui.error)
            state = ui.session_state["last_search"]
            assert state[2] == result
            trace["streamlit_app_test"] = {"warnings": [item.value for item in ui.warning]}
        (out / "trace.json").write_text(
            json.dumps(trace, indent=2, allow_nan=False), encoding="utf-8"
        )
        print(f"{path.name}: {result.status}, {result.eligible_count} eligible; {elapsed:.2f}s")


if __name__ == "__main__":
    main()
