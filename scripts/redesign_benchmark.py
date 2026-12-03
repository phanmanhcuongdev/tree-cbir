"""Compare frozen representations on image-only morphology judgments."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter

import numpy as np

from tree_cbir.config import FEATURE_GROUP_SLICES
from tree_cbir.features.crown_structure import extract_crown, group_distances
from tree_cbir.features.foreground_probe import foreground_profile
from tree_cbir.normalization import fit_minmax, normalize_features
from tree_cbir.preprocessing import preprocess_image
from tree_cbir.similarity import RankingProfile, Record, rank

VARIANTS = {
    "gradient": (1, 0, 0),
    "profile": (0, 1, 0),
    "appearance": (0, 0, 1),
    "structure": (0.5, 0.5, 0),
    "shape-led": (0.3, 0.7, 0),
    "mixed": (0.5, 0.4, 0.1),
}


def load_features(images, cache):
    if cache.exists():
        with np.load(cache, allow_pickle=False) as data:
            return {key: data[key] for key in data.files}
    names = sorted(p.name for p in images.glob("*.jpg"))
    vectors, seconds, usability = [], [], []
    for name in names:
        start = perf_counter()
        result = extract_crown(preprocess_image(images / name).rgb)
        seconds.append(perf_counter() - start)
        vectors.append(result.vector)
        usability.append(result.usable)
    features = dict(names=names, x=np.stack(vectors), usable=usability, seconds=seconds)
    np.savez_compressed(cache, **features)
    return {key: np.asarray(value) for key, value in features.items()}


def baseline_models(legacy, fit_ids):
    rows = legacy["per_image"]
    ids = [name for name in fit_ids if name in rows]
    profile_id = legacy["profile"]
    fit = fit_minmax(
        np.array([rows[name]["raw"] for name in ids], dtype=float),
        np.array([rows[name]["valid"] for name in ids], dtype=bool),
        feature_profile_id=profile_id,
        fit_manifest_id="redesign-disjoint-baseline-fit-v1",
    )
    weights = [
        w if fit.active[positions].any() else 0
        for w, positions in zip(
            (0.35, 0.30, 0.15, 0.10, 0.10), FEATURE_GROUP_SLICES.values(), strict=True
        )
    ]
    profile = RankingProfile(
        "legacy-disjoint-bounded",
        profile_id,
        fit.fit_id,
        fit.active,
        tuple(w / sum(weights) for w in weights),
        0.50,
        0.45,
    )
    records = {}
    for name, row in rows.items():
        z = normalize_features(
            np.array(row["raw"], dtype=float),
            np.array(row["valid"], dtype=bool),
            fit=fit,
            feature_profile_id=profile_id,
        )
        records[name] = Record(name, z.values, z.valid & fit.active, profile_id, fit.fit_id)
    return profile, records


def summarize(cases):
    judged = [row for row in cases if row["relevance_denominator"] is not None]
    recalls = [row["recall_at_5"] for row in judged if row["recall_at_5"] is not None]
    return {
        "queries": len(cases),
        "judged_queries": len(judged),
        "full_top5": sum(len(row["top5"]) == 5 for row in cases),
        "full_top5_on_fit_complement": sum(row["full_gallery_top5_count"] == 5 for row in cases),
        "macro_precision_at_5": float(np.mean([row["precision_at_5"] for row in judged]))
        if judged
        else None,
        "macro_recall_at_5": float(np.mean(recalls)) if recalls else None,
        "recall_query_count": len(recalls),
        "median_rank_seconds": float(np.median([row["rank_seconds"] for row in cases])),
        "cases": cases,
    }


def case_metrics(name, top, label, labels, gallery, elapsed, full_count):
    relevant = None if label == "?" else sum(labels[item] == label for item in gallery)
    hits = None if relevant is None else sum(labels[item] == label for item in top)
    return {
        "id": name,
        "label": label,
        "top5": top,
        "rank_seconds": elapsed,
        "full_gallery_top5_count": full_count,
        "relevance_denominator": relevant,
        "precision_at_5": hits / 5 if hits is not None else None,
        "recall_at_5": hits / relevant if relevant else None,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("images", type=Path)
    p.add_argument("split", type=Path)
    p.add_argument("labels", type=Path, nargs="+")
    p.add_argument("--legacy", required=True, type=Path)
    p.add_argument("--cache", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--frozen", type=Path)
    p.add_argument("--foreground-probe", action="store_true")
    args = p.parse_args()
    if args.output.exists():
        p.error("use a new output path")
    split = json.loads(args.split.read_text())
    labels = {}
    for file in args.labels:
        rows = csv.DictReader(file.read_text(encoding="utf-8-sig").splitlines())
        labels.update({r["image_id"]: r["form"] for r in rows})
    cache = load_features(args.images, args.cache)
    names, vectors, usable = cache["names"], cache["x"], cache["usable"]
    pos = {name: i for i, name in enumerate(names)}
    judged = [name for name in split["judged_gallery"] if labels[name] != "?"]
    held_out = set(
        split["development_queries"] + split["validation_queries"] + split["assessment_queries"]
    )
    full = sorted(set(names) - held_out - {"103.jpg", "113.jpg"})
    profile, baseline = baseline_models(json.loads(args.legacy.read_text(encoding="utf-8")), full)
    candidates = [baseline[name] for name in judged if name in baseline]
    baseline_full = [baseline[name] for name in full if name in baseline]
    if len(candidates) != len(judged):
        raise ValueError("the comparison gallery requires all baseline records")

    variants = VARIANTS
    profiles = {}
    if args.foreground_probe:
        variants = {"foreground-35": (0.65, 0, 0, 0.35), "foreground-65": (0.35, 0, 0, 0.65)}
        profiles = {
            name: foreground_profile(preprocess_image(args.images / name).rgb)
            for name in sorted(
                set(full) | set(split["development_queries"]) | set(split["validation_queries"])
            )
        }
        supported = sum(x is not None for x in profiles.values())
        print(f"Foreground proposal accepted in {supported}/{len(profiles)}")
    roles = ("development_queries", "validation_queries")
    if args.frozen is not None:
        frozen = json.loads(args.frozen.read_text())
        variants = {frozen["method"]: tuple(frozen["weights"])}
        roles = ("assessment_queries",)

    def ranked(name, items, weights):
        if not usable[pos[name]]:
            return []
        ids = [i for i in items if usable[pos[i]]]
        distances = group_distances(vectors[pos[name]], vectors[[pos[i] for i in ids]])
        if len(weights) == 4:
            query_fg = profiles[name]
            fg = [
                np.abs(query_fg - profiles[i]).mean()
                if query_fg is not None and profiles[i] is not None
                else distances[j, 0]
                for j, i in enumerate(ids)
            ]
            distances = np.column_stack((distances, fg))
        distances = distances @ weights
        ordered = sorted(zip(distances, ids, strict=True))
        return [image_id for _, image_id in ordered[:5]]

    result = {
        "judged_gallery_size": len(judged),
        "fit_complement_size": len(full),
        "label_files_sha256": [sha256(p.read_bytes()).hexdigest() for p in args.labels],
        "n_usable": int(usable.sum()),
        "n_total": len(names),
        "extraction_median_p90_s": np.percentile(cache["seconds"], [50, 90]).tolist(),
        "dimension_with_empirical_range": int((np.ptp(vectors[usable], axis=0) > 1e-6).sum()),
        "foreground_proposal_counts": [
            sum(value is not None for value in profiles.values()),
            len(profiles),
        ],
        "sets": {},
    }
    for role in roles:
        scores = {method: [] for method in ["legacy", *variants]}
        for name in split[role]:
            label = labels[name]
            start = perf_counter()
            old = rank(baseline[name], candidates, profile) if name in baseline else None
            elapsed = perf_counter() - start
            matches = [m.image_id for m in old.matches] if old else []
            old_full = rank(baseline[name], baseline_full, profile) if name in baseline else None
            scores["legacy"].append(
                case_metrics(
                    name,
                    matches,
                    label,
                    labels,
                    judged,
                    elapsed,
                    len(old_full.matches) if old_full else 0,
                )
            )
            for method, weights in variants.items():
                start = perf_counter()
                top = ranked(name, judged, weights)
                elapsed = perf_counter() - start
                full_count = len(ranked(name, full, weights))
                scores[method].append(
                    case_metrics(name, top, label, labels, judged, elapsed, full_count)
                )
        result["sets"][role] = {method: summarize(cases) for method, cases in scores.items()}
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
