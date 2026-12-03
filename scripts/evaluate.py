"""Evaluate explicit query cases; the standalone demo uses synthetic data only."""

import argparse
import csv
import json
from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from tree_cbir.models import SegmentationStatus
from tree_cbir.services.retrieval import (
    FixtureGallery,
    build_query_trace,
    fixture_png,
    load_backend,
    retrieve,
)
from tree_cbir.similarity import (
    ranking_profile_digest,
    ranking_profile_from_data,
)


def pixel_metrics(predicted, reference, ignore=None):
    """Offline mask arithmetic; undefined denominators are null, including empty/empty."""
    if (
        predicted.dtype != bool
        or reference.dtype != bool
        or predicted.ndim != 2
        or predicted.shape != reference.shape
    ):
        raise ValueError("expected aligned two-dimensional bool masks")
    ignore = np.zeros_like(reference) if ignore is None else ignore
    if ignore.dtype != bool or ignore.shape != reference.shape:
        raise ValueError("invalid annotation ignore mask")
    support = ~ignore
    prediction, truth = predicted & support, reference & support
    tp = int(np.count_nonzero(prediction & truth))
    fp = int(np.count_nonzero(prediction & ~truth))
    fn = int(np.count_nonzero(~prediction & truth))

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "predicted_area": tp + fp,
        "reference_area": tp + fn,
        "annotated_pixels": int(support.sum()),
        "iou": ratio(tp, tp + fp + fn),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "dice": ratio(2 * tp, 2 * tp + fp + fn),
    }


def _artifact(spec, directory):
    if not isinstance(spec, dict) or not isinstance(spec.get("path"), str) or not spec["path"]:
        raise ValueError("artifact requires a path and SHA-256")
    expected = spec.get("sha256", "")
    if (
        not isinstance(expected, str)
        or len(expected) != 64
        or any(c not in "0123456789abcdef" for c in expected)
    ):
        raise ValueError("artifact SHA-256 must contain 64 lowercase hex digits")
    source = (directory / spec["path"]).resolve().read_bytes()
    if sha256(source).hexdigest() != expected:
        raise ValueError("artifact checksum mismatch")
    return source


def _mask_artifact(spec, directory):
    with Image.open(BytesIO(_artifact(spec, directory))) as image:
        if image.format != "PNG":
            raise ValueError("annotation masks must use lossless PNG")
        values = np.array(image)
    if (
        values.shape != (1024, 768)
        or values.dtype != np.uint8
        or not np.isin(values, [0, 255]).all()
    ):
        raise ValueError("mask must be canonical grayscale PNG with only 0/255 pixels")
    return values == 255


def _protocol_header(path, schema):
    path = Path(path).resolve()
    source = path.read_bytes()
    protocol = json.loads(source)
    if protocol.get("schema") != schema or protocol.get("status") != "frozen":
        raise ValueError("expected a supported frozen protocol; draft templates are not runnable")
    if not isinstance(protocol.get("protocol_id"), str) or not protocol["protocol_id"].strip():
        raise ValueError("protocol identity is required")
    mode = protocol.get("mode")
    if mode not in ("real", "synthetic_fixture"):
        raise ValueError("protocol mode must be explicit")
    if protocol.get("split") not in ("development", "held_out", "fixture") or (
        (mode == "synthetic_fixture") != (protocol.get("split") == "fixture")
    ):
        raise ValueError("protocol mode/split mismatch")
    allowed = None
    if mode == "real":
        if (
            not isinstance(protocol.get("approval_ref"), str)
            or not protocol["approval_ref"].strip()
        ):
            raise ValueError("real protocol requires the recorded owner approval reference")
        raw = _artifact(protocol.get("dataset_manifest"), path.parent)
        rows = list(csv.DictReader(StringIO(raw.decode("utf-8-sig"))))
        if not rows or "output_sha256" not in rows[0]:
            raise ValueError("expected the approved standardization manifest")
        allowed = {row["output_sha256"] for row in rows}
    return protocol, path.parent, sha256(source).hexdigest(), allowed


def _verified_image(spec, directory, allowed):
    source = _artifact(spec, directory)
    if allowed is not None and spec["sha256"] not in allowed:
        raise ValueError("image does not belong to the approved dataset manifest")
    with Image.open(BytesIO(source)) as image:
        if image.size != (768, 1024) or image.mode != "RGB":
            raise ValueError("evaluation images must be standardized 768x1024 RGB")
    return source


def _annotation_metadata(annotation):
    if not isinstance(annotation, dict) or annotation.get("independent") is not True:
        raise ValueError("independent reference annotation is required")
    for field in ("author", "reviewer", "date", "tool", "version"):
        if not isinstance(annotation.get(field), str) or not annotation[field].strip():
            raise ValueError("annotation provenance is incomplete")
    date.fromisoformat(annotation["date"])


def evaluate_segmentation_manifest(path):
    """Score saved predictions offline; reference artifacts never reach runtime inference."""
    protocol, directory, digest, allowed = _protocol_header(path, "task-c-segmentation-v1")
    if (
        not isinstance(protocol.get("annotation_guide"), str)
        or not protocol["annotation_guide"].strip()
    ):
        raise ValueError("a versioned annotation guide is required")
    cases = protocol.get("cases", [])
    if not cases or len({row["image_id"] for row in cases}) != len(cases):
        raise ValueError("expected nonempty unique segmentation cases")
    if len({row["image"]["sha256"] for row in cases}) != len(cases):
        raise ValueError("duplicate segmentation image hashes")
    rows = []
    for case in cases:
        _verified_image(case["image"], directory, allowed)
        _annotation_metadata(case.get("annotation"))
        if not case.get("prediction_profile_id") or not case.get("prediction_code_checkpoint"):
            raise ValueError("prediction profile and code checkpoint are required")
        tree = _mask_artifact(case["tree_reference"], directory)
        predictions = {}
        references, ignored = {}, {}
        row = {
            "image_id": case["image_id"],
            "source_sha256": case["image"]["sha256"],
            "prediction_profile_id": case["prediction_profile_id"],
            "prediction_code_checkpoint": case["prediction_code_checkpoint"],
            "annotation": case["annotation"],
            "regions": {},
        }
        for name in ("root", "ground", "background"):
            region = case[name]
            truth = _mask_artifact(region["reference"], directory)
            predicted = _mask_artifact(region["prediction"], directory)
            ignore = (
                _mask_artifact(region["ignore"], directory)
                if region.get("ignore")
                else np.zeros_like(truth)
            )
            stats = pixel_metrics(predicted, truth, ignore)
            predictions[name] = predicted
            references[name], ignored[name] = truth, ignore
            entry = {
                "pixels": stats,
                "ignored_pixels": int(ignore.sum()),
                "reference_sha256": region["reference"]["sha256"],
                "prediction_sha256": region["prediction"]["sha256"],
                "ignore_sha256": region["ignore"]["sha256"] if region.get("ignore") else None,
            }
            if name == "root":
                visibility = region.get("visibility")
                if visibility not in ("visible", "confirmed_absent", "unknown"):
                    raise ValueError("invalid reference root visibility")
                if (visibility == "visible" and not stats["reference_area"]) or (
                    visibility == "confirmed_absent" and stats["reference_area"]
                ):
                    raise ValueError("root reference visibility contradicts its annotated mask")
                if visibility != "unknown" and not stats["annotated_pixels"]:
                    raise ValueError("determinate root visibility requires annotated support")
                if np.any(truth & ~tree & ~ignore):
                    raise ValueError("tree reference must include all annotated root positives")
                state = SegmentationStatus(region["prediction_state"])
                if state == SegmentationStatus.CONFIRMED_ABSENT and predicted.any():
                    raise ValueError("confirmed-absent prediction contains positive pixels")
                outcome = (
                    "failed"
                    if state in (SegmentationStatus.FAILED, SegmentationStatus.UNAVAILABLE)
                    else "visible"
                    if state == SegmentationStatus.RELIABLE and predicted.any()
                    else "absent"
                    if state == SegmentationStatus.CONFIRMED_ABSENT
                    else "abstained"
                )
                if visibility == "unknown":
                    entry["pixels"] = None
                entry.update(
                    reference_visibility=visibility, prediction_state=state.value, outcome=outcome
                )
                entry["positive_pixels_on_verified_negative"] = (
                    stats["predicted_area"] if visibility == "confirmed_absent" else None
                )
            else:
                if np.any(truth & tree & ~ignore):
                    raise ValueError("context reference contains annotated tree/root positives")
                entry["tree_contamination_pixels"] = int(
                    np.count_nonzero(predicted & tree & ~ignore)
                )
            row["regions"][name] = entry
        row["ground_background_overlap_pixels"] = int(
            np.count_nonzero(predictions["ground"] & predictions["background"])
        )
        jointly_annotated = ~(ignored["ground"] | ignored["background"])
        if np.any(references["ground"] & references["background"] & jointly_annotated):
            raise ValueError("ground/background reference regions overlap")
        rows.append(row)
    summary = {}
    for name in ("root", "ground", "background"):
        summary[name] = {}
        for metric in ("iou", "precision", "recall", "dice"):
            values = [
                row["regions"][name]["pixels"][metric]
                for row in rows
                if row["regions"][name]["pixels"] is not None
                and row["regions"][name]["pixels"][metric] is not None
                and (name != "root" or row["regions"][name]["reference_visibility"] == "visible")
            ]
            summary[name][metric] = {
                "mean": float(np.mean(values)) if values else None,
                "count": len(values),
            }
    roots = [row["regions"]["root"] for row in rows]
    negatives = [row for row in roots if row["reference_visibility"] == "confirmed_absent"]
    summary["root"]["visibility_counts"] = {
        f"{visibility}/{outcome}": sum(
            row["reference_visibility"] == visibility and row["outcome"] == outcome for row in roots
        )
        for visibility in ("visible", "confirmed_absent", "unknown")
        for outcome in ("visible", "absent", "abstained", "failed")
    }
    summary["root"]["verified_negative_count"] = len(negatives)
    positives = [row for row in roots if row["reference_visibility"] == "visible"]
    summary["root"]["visible_reference_count"] = len(positives)
    summary["root"]["visible_detection_sensitivity"] = (
        sum(row["outcome"] == "visible" for row in positives) / len(positives)
        if positives
        else None
    )
    summary["root"]["false_positive_pixels_on_verified_negatives"] = sum(
        row["positive_pixels_on_verified_negative"] for row in negatives
    )
    summary["root"]["false_positive_image_rate"] = (
        sum(row["positive_pixels_on_verified_negative"] > 0 for row in negatives) / len(negatives)
        if negatives
        else None
    )
    return {
        "mode": protocol["mode"],
        "split": protocol["split"],
        "annotation_guide": protocol["annotation_guide"],
        "protocol_id": protocol["protocol_id"],
        "protocol_sha256": digest,
        "quality_gate": "NOT_ASSESSED",
        "cases": len(rows),
        "summary": summary,
        "results": rows,
    }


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


def load_retrieval_protocol(path):
    """Verify frozen inputs and assessor judgments without invoking an extractor."""
    protocol, directory, digest, allowed = _protocol_header(path, "task-c-retrieval-v1")
    if not protocol.get("relevance_rubric") or not protocol.get("gallery_id"):
        raise ValueError("relevance rubric and gallery ID are required")
    profile = ranking_profile_from_data(protocol.get("ranking", {}))
    gallery, queries = protocol.get("gallery", []), protocol.get("queries", [])
    if not gallery or not queries:
        raise ValueError("protocol requires gallery and query manifests")
    gallery_hashes, query_hashes = {}, set()
    gallery_groups, query_groups = set(), set()
    identifiers = set()
    complete_groups = True
    for row, id_field, group_set in [
        *((row, "image_id", gallery_groups) for row in gallery),
        *((row, "query_id", query_groups) for row in queries),
    ]:
        identifier = row.get(id_field)
        if not isinstance(identifier, str) or not identifier.strip() or identifier in identifiers:
            raise ValueError("duplicate or overlapping query/gallery IDs")
        identifiers.add(identifier)
        _verified_image(row["image"], directory, allowed)
        image_hash = row["image"]["sha256"]
        if image_hash in gallery_hashes.values() or image_hash in query_hashes:
            raise ValueError("duplicate or overlapping query/gallery image hashes")
        if id_field == "image_id":
            gallery_hashes[identifier] = image_hash
        else:
            query_hashes.add(image_hash)
        group = row.get("group_id")
        if group is None:
            complete_groups = False
        elif not isinstance(group, str) or not group.strip():
            raise ValueError("group ID must be a known nonempty identity or null")
        else:
            group_set.add(group)
    if gallery_groups & query_groups:
        raise ValueError("known same-tree/near-duplicate group leakage")
    gallery_ids = set(gallery_hashes)
    cases = []
    for row in queries:
        scope = row.get("judgment_scope")
        judgments = row.get("judgments")
        relevant, judged, total = None, None, None
        if scope == "none":
            if judgments not in (None, {}) or row.get("relevant_total") is not None:
                raise ValueError("unjudged query cannot carry relevance claims")
        elif scope in ("partial", "complete"):
            if (
                not isinstance(judgments, dict)
                or not judgments
                or not set(judgments).issubset(gallery_ids)
                or any(type(v) is not bool for v in judgments.values())
            ):
                raise ValueError("judgments must map gallery IDs to explicit JSON booleans")
            assessors = row.get("assessors")
            if (
                not isinstance(assessors, list)
                or not assessors
                or not all(isinstance(a, str) and a.strip() for a in assessors)
            ):
                raise ValueError("judgments require assessor provenance")
            date.fromisoformat(row.get("assessment_date", ""))
            relevant = frozenset(key for key, value in judgments.items() if value)
            if scope == "complete":
                if set(judgments) != gallery_ids:
                    raise ValueError("complete judgments must cover the whole frozen gallery")
                total = len(relevant)
                if row.get("relevant_total", total) != total:
                    raise ValueError("relevant total contradicts complete judgments")
            else:
                judged = frozenset(judgments)
                total = row.get("relevant_total")
                if total is not None and (
                    not row.get("relevant_total_source")
                    or type(total) is not int
                    or not len(relevant) <= total <= len(gallery_ids)
                ):
                    raise ValueError("partial-judgment recall needs a sourced valid gallery total")
        else:
            raise ValueError("explicit judgment_scope is required")
        cases.append(
            EvaluationCase(
                row["query_id"], _artifact(row["image"], directory), relevant, judged, total
            )
        )
    return {
        "protocol": protocol,
        "protocol_sha256": digest,
        "profile": profile,
        "cases": tuple(cases),
        "gallery_hashes": gallery_hashes,
        "known_group_separation_verified": True,
        "all_group_identities_known": complete_groups,
    }


def evaluate_frozen_protocol(path, backend):
    loaded = load_retrieval_protocol(path)
    protocol, profile = loaded["protocol"], loaded["profile"]
    if protocol["mode"] != "real":
        raise ValueError("production backend requires an explicit real protocol")
    if protocol["gallery_id"] != backend.gallery_id or ranking_profile_digest(
        profile
    ) != ranking_profile_digest(backend.profile):
        raise ValueError("backend gallery or ranking configuration differs from frozen protocol")
    if dict(backend.image_sha256) != loaded["gallery_hashes"]:
        raise ValueError("backend candidate manifest differs from frozen protocol")
    report = evaluate_queries(
        loaded["cases"],
        extract=backend.query,
        gallery=backend.records,
        profile=profile,
        gallery_hashes=loaded["gallery_hashes"].values(),
    )
    report.update(
        mode="real",
        split=protocol["split"],
        protocol_id=protocol["protocol_id"],
        protocol_sha256=loaded["protocol_sha256"],
        gallery_id=backend.gallery_id,
        relevance_rubric=protocol["relevance_rubric"],
        approval_ref=protocol["approval_ref"],
        known_group_separation_verified=loaded["known_group_separation_verified"],
        all_group_identities_known=loaded["all_group_identities_known"],
        quality_gate="NOT_ASSESSED",
    )
    return report


def write_protocol_templates(directory):
    """Create empty drafts; never invent corpus identities, annotations or approvals."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    common = {
        "status": "draft",
        "mode": "real",
        "split": "development",
        "protocol_id": None,
        "approval_ref": None,
        "dataset_manifest": None,
    }
    templates = {
        "retrieval_protocol.json": {
            **common,
            "schema": "task-c-retrieval-v1",
            "gallery_id": None,
            "relevance_rubric": "task-c-relevance-proposal-v1 (pending owner review)",
            "ranking": None,
            "gallery": [],
            "queries": [],
        },
        "segmentation_protocol.json": {
            **common,
            "schema": "task-c-segmentation-v1",
            "annotation_guide": "task-c-label-guide-proposal-v1",
            "cases": [],
        },
        "ranking_proposal.json": {
            "status": "draft",
            "approval_ref": None,
            "metric": "bounded-mae-with-unit-missing-cost-v1",
            "group_order": ["trunk", "canopy", "branch", "root", "context"],
            "proposed_weights": [0.35, 0.30, 0.15, 0.10, 0.10],
            "proposed_min_query_coverage": 0.5,
            "proposed_min_pair_coverage": 0.45,
            "morphology_gate": "positive shared trunk or canopy evidence",
            "profile_id": None,
            "extractor_id": None,
            "fit_id": None,
            "active": None,
            "note": "Uncalibrated development proposal; do not enable as production defaults.",
        },
    }
    if any((directory / name).exists() for name in templates):
        raise FileExistsError("template destination already contains a draft/frozen file")
    for name, payload in templates.items():
        with (directory / name).open("x", encoding="utf-8") as output:
            json.dump(payload, output, indent=2, allow_nan=False)
            output.write("\n")
    return {"status": "DRAFT", "created": [str(directory / name) for name in templates]}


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
        except Exception as error:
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
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--fixture", action="store_true")
    modes.add_argument("--init-protocols", type=Path, metavar="NEW_DIRECTORY")
    modes.add_argument("--validate-protocol", type=Path)
    modes.add_argument("--protocol", type=Path, help="Frozen real retrieval protocol")
    modes.add_argument(
        "--segmentation", type=Path, help="Frozen offline prediction/reference manifest"
    )
    parser.add_argument("--backend", help="Explicit local module:factory for M2/M3")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--comparisons", action="store_true", help="Fixed fixture ablations and weights"
    )
    args = parser.parse_args()
    if args.comparisons and not args.fixture:
        parser.error("--comparisons is fixture-only; freeze real comparison profiles independently")
    if args.init_protocols:
        report = write_protocol_templates(args.init_protocols)
    elif args.validate_protocol:
        loaded = load_retrieval_protocol(args.validate_protocol)
        report = {
            "status": "INPUTS_VERIFIED",
            "quality_gate": "NOT_ASSESSED",
            "mode": loaded["protocol"]["mode"],
            "protocol_sha256": loaded["protocol_sha256"],
            "queries": len(loaded["cases"]),
            "gallery": len(loaded["gallery_hashes"]),
            "all_group_identities_known": loaded["all_group_identities_known"],
        }
    elif args.segmentation:
        report = evaluate_segmentation_manifest(args.segmentation)
    elif args.protocol:
        backend = load_backend(args.backend)
        if backend is None:
            parser.error("real evaluation requires a configured M2/M3 backend")
        report = evaluate_frozen_protocol(args.protocol, backend)
    else:
        report = _fixture_report(args.comparisons)
    encoded = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        # Never replace a frozen result from an earlier run.
        with args.output.open("x", encoding="utf-8") as output:
            output.write(encoded + "\n")
    print(encoded)


def _fixture_report(comparisons):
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
    if comparisons:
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
    return report


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        raise SystemExit(f"BLOCKED ({type(error).__name__}): {error}") from None
