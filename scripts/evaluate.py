"""Evaluate explicit query cases; the standalone demo uses synthetic data only."""

import argparse
import json
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np

from tree_cbir.services.retrieval import FixtureGallery, build_query_trace, fixture_png, retrieve


def evaluate_five(ids, relevant, *, judged=None, relevant_total=None):
    """Use five slots; partial judgments cannot establish precision or total recall.

    ``judged=None`` with a relevance set declares a complete gallery relevance
    set (as in the fixture). ``relevant=None`` means no relevance judgments.
    For partial judgments, supply judged IDs and an independently known relevant
    total if available. Unjudged returned images are never assumed irrelevant.
    """
    if len(ids) > 5 or len(set(ids)) != len(ids):
        raise ValueError("expected at most five distinct results")
    if relevant is None:
        return {"precision_at_5": None, "recall_at_5": None}
    relevant = set(relevant)
    if judged is not None and not relevant.issubset(judged):
        raise ValueError("relevant IDs must have judgments")
    if relevant_total is None and judged is None:
        relevant_total = len(relevant)
    if relevant_total is not None and (
        not isinstance(relevant_total, int) or relevant_total < len(relevant)
    ):
        raise ValueError("invalid relevant gallery total")
    hits = len(set(ids) & relevant)
    all_judged = judged is None or set(ids).issubset(judged)
    return {
        "precision_at_5": hits / 5 if all_judged else None,
        "recall_at_5": hits / relevant_total if all_judged and relevant_total else None,
    }


@dataclass(frozen=True)
class EvaluationCase:
    query_id: str
    source: bytes
    relevant: frozenset[str] | None = None
    judged: frozenset[str] | None = None
    relevant_total: int | None = None


def evaluate_queries(cases, *, extract, gallery, profile, gallery_hashes=None):
    """Keep failures and abstentions in the denominator; do not fit/tune anything.

    The caller supplies frozen splits, relevance protocol and accepted M2/M3
    dependencies. This runner verifies ID separation and, when supplied, exact
    image hash separation. Near-duplicate/same-tree separation remains a dataset
    review obligation. Runtime excludes gallery construction and includes image
    preprocessing, extraction, supplied normalization and exhaustive ranking.
    """
    cases, gallery = tuple(cases), tuple(gallery)
    if not cases or len({case.query_id for case in cases}) != len(cases):
        raise ValueError("expected nonempty cases with unique query IDs")
    gallery_ids = {record.image_id for record in gallery}
    hashes = [sha256(case.source).hexdigest() for case in cases]
    if any(not case.query_id.strip() or case.query_id in gallery_ids for case in cases):
        raise ValueError("query/gallery ID leakage")
    if len(set(hashes)) != len(hashes):
        raise ValueError("duplicate query image hashes")
    if gallery_hashes is not None and set(hashes) & set(gallery_hashes):
        raise ValueError("query/gallery image hash leakage")
    for case in cases:
        if case.relevant is not None and not set(case.relevant).issubset(gallery_ids):
            raise ValueError("relevance refers to an image outside the gallery")
        if case.judged is not None and not set(case.judged).issubset(gallery_ids):
            raise ValueError("judgments refer to an image outside the gallery")
        evaluate_five([], case.relevant, judged=case.judged, relevant_total=case.relevant_total)
    rows = []
    for case, image_hash in zip(cases, hashes, strict=True):
        started = perf_counter()
        row = {"query_id": case.query_id, "source_sha256": image_hash}
        try:
            _, evidence, result = retrieve(
                case.source, extract=extract, gallery=gallery, profile=profile
            )
            ids = [match.image_id for match in result.matches]
            row.update(
                status=result.status,
                ids=ids,
                eligible=result.eligible_count,
                valid_features=int(evidence.raw_valid.sum()),
                scoring_features=int((evidence.record.valid & profile.active).sum()),
                trace=build_query_trace(evidence, result, profile),
            )
        except (ValueError, RuntimeError) as error:
            ids = []
            row.update(status="failed", ids=[], eligible=0, error_type=type(error).__name__)
        row["query_seconds"] = perf_counter() - started
        row.update(
            evaluate_five(
                ids, case.relevant, judged=case.judged, relevant_total=case.relevant_total
            )
        )
        rows.append(row)

    def mean_metric(name, successful_only=False):
        values = [
            row[name]
            for row in rows
            if row[name] is not None and (not successful_only or row["status"] == "ok")
        ]
        return {"mean": float(np.mean(values)) if values else None, "count": len(values)}

    completed = sum(row["status"] == "ok" for row in rows)
    return {
        "profile": profile.profile_id,
        "extractor": profile.extractor_id,
        "fit": profile.fit_id,
        "weights": list(profile.weights),
        "min_query_coverage": profile.min_query_coverage,
        "min_pair_coverage": profile.min_pair_coverage,
        "queries": len(rows),
        "completed": completed,
        "completion_rate": completed / len(rows),
        "failures": sum(row["status"] == "failed" for row in rows),
        "id_separation_verified": True,
        "hash_separation_verified": gallery_hashes is not None,
        "latency_seconds": {
            "median": float(np.median([row["query_seconds"] for row in rows])),
            "p95": float(np.percentile([row["query_seconds"] for row in rows], 95)),
            "count": len(rows),
        },
        "precision_at_5": mean_metric("precision_at_5"),
        "recall_at_5": mean_metric("recall_at_5"),
        "successful_precision_at_5": mean_metric("precision_at_5", True),
        "successful_recall_at_5": mean_metric("recall_at_5", True),
        "results": rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", action="store_true", required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--comparisons", action="store_true", help="Fixed fixture ablations and weights"
    )
    args = parser.parse_args()
    gallery = FixtureGallery()
    # Synthetic relevance rule fixed before scoring: size within 4 of the query size 25.
    relevant = {"tree-22", "tree-28"}
    cases = [EvaluationCase("unseen-fixture-25", fixture_png(25), frozenset(relevant))]
    hashes = {sha256(image).hexdigest() for image in gallery.images.values()}
    report = evaluate_queries(
        cases,
        extract=gallery.extract,
        gallery=gallery.records,
        profile=gallery.profile,
        gallery_hashes=hashes,
    )
    report["mode"] = "synthetic_fixture"
    if args.comparisons:
        # Fixed before evaluation; these are arithmetic demonstrations, not tuning
        # or production settings. Each alternative keeps both morphology groups.
        alternatives = {
            "without_root": (0.5, 0.45, 0, 0, 0.05),
            "without_context": (0.475, 0.425, 0, 0.1, 0),
            "trunk_canopy": (0.55, 0.45, 0, 0, 0),
            "trunk_priority": (0.6, 0.25, 0, 0.1, 0.05),
            "canopy_priority": (0.25, 0.6, 0, 0.1, 0.05),
        }
        report["comparisons"] = {
            name: evaluate_queries(
                cases,
                extract=gallery.extract,
                gallery=gallery.records,
                profile=replace(gallery.profile, profile_id=f"fixture-{name}-v1", weights=weights),
                gallery_hashes=hashes,
            )
            for name, weights in alternatives.items()
        }
    encoded = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        # Never replace a frozen result from an earlier run.
        with args.output.open("x", encoding="utf-8") as output:
            output.write(encoded + "\n")
    print(encoded)


if __name__ == "__main__":
    main()
