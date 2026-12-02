"""One predeclared V3 training and paired Hybrid development benchmark."""

import argparse
import csv
import json
import platform
import subprocess
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from types import MappingProxyType

import cv2
import joblib
import numpy as np
import PIL
import skimage
import sklearn
from sklearn.ensemble import RandomForestClassifier

from tree_cbir.segmentation.annotations import rasterize_annotation
from tree_cbir.segmentation.superpixel_labels import compute_mask_metrics, label_superpixels
from tree_cbir.segmentation.trunk import segment_trunk
from tree_cbir.segmentation.trunk_v3 import (
    V3_SLIC,
    V3_THRESHOLD,
    load_trusted_v3_model,
    predict_trunk_v3,
)
from tree_cbir.utils.geometry import horizontal_bounds

from .development import (
    RegionSplit,
    VerifiedBundles,
    audit_cross_split_images,
    load_verified_development,
    read_rgb,
    sha_file,
)

SEED = 20261202
RF_PARAMETERS = MappingProxyType(
    {
        "n_estimators": 128,
        "max_depth": 14,
        "min_samples_leaf": 4,
        "max_features": "sqrt",
        "criterion": "gini",
        "bootstrap": True,
        "class_weight": None,
        "n_jobs": 1,
        "random_state": SEED,
    }
)
USABLE_MIN = MappingProxyType({"iou": 0.5, "precision": 0.7, "recall": 0.6})
PROPOSAL_MIN_IOU_GAIN = 0.05
PROPOSAL_MIN_USABLE_GAIN = 2
WIDTH_THIN_PX = 40
WIDTH_WIDE_PX = 90
SHORT_VISIBLE_SPAN_PX = 256
METRICS = ("iou", "dice", "precision", "recall", "false_positive_pixels", "false_negative_pixels")


def fit_random_forest(training: RegionSplit) -> RandomForestClassifier:
    if training.role != "train":
        raise ValueError("V3 fitting requires train-role features")
    selected = training.labels != -1
    labels = training.labels[selected]
    if not np.array_equal(np.unique(labels), [0, 1]):
        raise ValueError("V3 requires both labeled training classes")
    weights = training.fit_weights[selected]
    if not np.allclose(np.bincount(labels, weights=weights), len(labels) / 2, rtol=1e-10):
        raise ValueError("exported image-uniform/class-balanced weights differ from protocol")
    return RandomForestClassifier(**RF_PARAMETERS).fit(
        training.features[selected], labels, sample_weight=weights
    )


def write_json(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def summary(values) -> dict[str, float | int | None]:
    numbers = [value for value in values if value is not None]
    return {
        "n": len(numbers),
        "mean": float(np.mean(numbers)) if numbers else None,
        "median": float(np.median(numbers)) if numbers else None,
        "p90": float(np.percentile(numbers, 90)) if numbers else None,
    }


def mask_geometry(mask):
    rows = np.flatnonzero(mask.any(axis=1))
    if not rows.size:
        return None
    left, right = horizontal_bounds(mask, rows)
    center = (left + right) / 2.0
    return {
        "upper": (float(center[0]), int(rows[0])),
        "base": (float(center[-1]), int(rows[-1])),
        "width": float(np.median(right - left)),
        "height": int(rows[-1] - rows[0] + 1),
    }


def scores(mask, reference, reference_geometry) -> dict:
    result = asdict(compute_mask_metrics(mask, reference))
    result["usable"] = all(result[key] >= threshold for key, threshold in USABLE_MIN.items())
    geometry = mask_geometry(mask)
    result.update(
        false_positive_pixels=int(np.count_nonzero(mask & ~reference)),
        false_negative_pixels=int(np.count_nonzero(~mask & reference)),
        mask_geometry=geometry,
        base_point_error_px=None
        if geometry is None
        else float(np.linalg.norm(np.subtract(geometry["base"], reference_geometry["base"]))),
        upper_point_error_px=None
        if geometry is None
        else float(np.linalg.norm(np.subtract(geometry["upper"], reference_geometry["upper"]))),
        width_absolute_error_px=None
        if geometry is None
        else abs(geometry["width"] - reference_geometry["width"]),
    )
    return result


def error_overlay(rgb, predicted, reference):
    overlay = rgb.copy()
    for mask, color in (
        (predicted & reference, (55, 200, 90)),
        (predicted & ~reference, (242, 60, 60)),
        (~predicted & reference, (70, 150, 255)),
    ):
        overlay[mask] = np.rint(0.45 * rgb[mask] + 0.55 * np.asarray(color)).astype(np.uint8)
    return overlay


def save_panels(folder: Path, name, rgb, reference, hybrid, v3) -> None:
    image_folder = folder / Path(name).stem
    image_folder.mkdir()
    for filename, image, convert in (
        ("rgb.png", rgb, True),
        ("reference.png", reference.astype(np.uint8) * 255, False),
        ("hybrid_mask.png", hybrid.astype(np.uint8) * 255, False),
        ("v3_mask.png", v3.astype(np.uint8) * 255, False),
        ("hybrid_errors.png", error_overlay(rgb, hybrid, reference), True),
        ("v3_errors.png", error_overlay(rgb, v3, reference), True),
    ):
        if convert:
            image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
        if not cv2.imwrite(str(image_folder / filename), image):
            raise OSError(f"cannot write benchmark panel {filename}")


def _verify_runtime_regions(prediction, validation, name, oracle) -> None:
    rows = validation.image_ids == name
    if (
        not np.array_equal(prediction.superpixels.region_ids, validation.region_ids[rows])
        or not np.array_equal(prediction.superpixels.region_areas, validation.region_areas[rows])
        or not np.allclose(
            prediction.features.features, validation.features[rows], atol=1e-7, rtol=1e-6
        )
        or not np.array_equal(oracle.labels, validation.labels[rows])
        or not np.allclose(oracle.overlaps, validation.overlaps[rows], atol=1e-12, rtol=0)
    ):
        raise ValueError(
            f"runtime regions or evaluation references differ from frozen export: {name}"
        )


def benchmark(output, verified_root, validation, annotations, model) -> list[dict]:
    with (
        verified_root / "outputs/trunk/p03_final/01_dataset_features/superpixel_oracle_results.csv"
    ).open(encoding="utf-8", newline="") as stream:
        oracle_baseline = {
            row["filename"]: float(row["oracle_iou"])
            for row in csv.DictReader(stream)
            if row["config_name"] == V3_SLIC.name and row["split"] == "val"
        }
    if oracle_baseline.keys() != validation.names:
        raise ValueError("historical oracle rows differ from the published validation set")
    comparison = output / "comparisons"
    comparison.mkdir()
    rows = []
    for name in sorted(validation.names):
        rgb = read_rgb(verified_root, name)
        annotation = annotations[name]
        reference = rasterize_annotation(annotation)
        reference_geometry = mask_geometry(reference)
        start = perf_counter()
        hybrid = segment_trunk(rgb, method="hybrid")
        hybrid_seconds = perf_counter() - start
        start = perf_counter()
        v3 = predict_trunk_v3(rgb, model)
        v3_seconds = perf_counter() - start

        oracle = label_superpixels(v3.superpixels, reference)
        _verify_runtime_regions(v3, validation, name, oracle)
        if not np.isclose(oracle.oracle_metrics.iou, oracle_baseline[name], atol=1e-6, rtol=0):
            raise ValueError(f"historical oracle IoU differs for {name}")
        hybrid_scores = scores(hybrid.mask, reference, reference_geometry)
        v3_scores = scores(v3.mask, reference, reference_geometry)
        save_panels(comparison, name, rgb, reference, hybrid.mask, v3.mask)
        width = reference_geometry["width"]
        rows.append(
            {
                "image": name,
                "traits": list(annotation.traits),
                "width_bucket": "thin"
                if width < WIDTH_THIN_PX
                else "wide"
                if width >= WIDTH_WIDE_PX
                else "medium",
                "short_visible_span": reference_geometry["height"] <= SHORT_VISIBLE_SPAN_PX,
                "occluded_tag": bool(
                    {"occluded", "occlusion", "occluded_trunk"} & set(annotation.traits)
                ),
                "reference_geometry": reference_geometry,
                "hybrid": {
                    **hybrid_scores,
                    "seconds": hybrid_seconds,
                    "legacy_status": hybrid.diagnostics.get("status"),
                },
                "v3": {**v3_scores, "seconds": v3_seconds},
                "oracle_iou": oracle.oracle_metrics.iou,
                "oracle_iou_gap_v3": oracle.oracle_metrics.iou - v3_scores["iou"],
            }
        )
        print(f"Scored {len(rows)}/{len(validation.names)} validation images", flush=True)
    return rows


def summarize_benchmark(rows: list[dict]) -> dict:
    def group_summary(group_rows):
        return {
            "n": len(group_rows),
            **{
                method: {
                    **{
                        key: summary(row[method][key] for row in group_rows)
                        for key in (
                            *METRICS,
                            "seconds",
                            "base_point_error_px",
                            "upper_point_error_px",
                            "width_absolute_error_px",
                        )
                    },
                    "empty_mask_count": sum(
                        row[method]["mask_geometry"] is None for row in group_rows
                    ),
                    "usable": sum(row[method]["usable"] for row in group_rows),
                }
                for method in ("hybrid", "v3")
            },
            "oracle_iou": summary(row["oracle_iou"] for row in group_rows),
            "oracle_iou_gap_v3": summary(row["oracle_iou_gap_v3"] for row in group_rows),
        }

    groups = {
        "all": group_summary(rows),
        **{
            tag: group_summary([row for row in rows if row["width_bucket"] == tag])
            for tag in ("thin", "medium", "wide")
        },
        "short_visible_span": group_summary([row for row in rows if row["short_visible_span"]]),
        "occluded_tagged": group_summary([row for row in rows if row["occluded_tag"]]),
    }
    gains = np.array([row["v3"]["iou"] - row["hybrid"]["iou"] for row in rows])
    samples = np.random.default_rng(SEED).choice(gains, size=(10000, len(gains)), replace=True)
    lost = [row["image"] for row in rows if row["hybrid"]["usable"] and not row["v3"]["usable"]]
    gained = [row["image"] for row in rows if row["v3"]["usable"] and not row["hybrid"]["usable"]]
    gain = float(gains.mean())
    criteria_met = (
        gain >= PROPOSAL_MIN_IOU_GAIN
        and len(gained) - len(lost) >= PROPOSAL_MIN_USABLE_GAIN
        and not lost
    )
    return {
        "groups": groups,
        "paired_iou_gain": gain,
        "paired_iou_bootstrap_95_percent_descriptive": np.percentile(
            samples.mean(axis=1), [2.5, 97.5]
        ).tolist(),
        "hybrid_usable_lost": lost,
        "new_v3_usable": gained,
        "development_proposal_criteria_met": criteria_met,
        "largest_error_cases": {
            method: {
                key: sorted(rows, key=lambda row: -row[method][key])[0]["image"]
                for key in ("false_positive_pixels", "false_negative_pixels")
            }
            for method in ("hybrid", "v3")
        },
    }


def write_metrics_csv(output: Path, rows: list[dict]) -> None:
    fields = [
        "image",
        "width_bucket",
        "short_visible_span",
        "occluded_tag",
        "oracle_iou",
        "oracle_iou_gap_v3",
    ]
    method_fields = [
        *METRICS,
        "usable",
        "seconds",
        "base_point_error_px",
        "upper_point_error_px",
        "width_absolute_error_px",
    ]
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            fields + [f"{method}_{key}" for method in ("hybrid", "v3") for key in method_fields]
        )
        for row in rows:
            writer.writerow(
                [row[key] for key in fields]
                + [row[method][key] for method in ("hybrid", "v3") for key in method_fields]
            )


def split_summary(split: RegionSplit) -> dict:
    return {
        "image_ids": sorted(split.names),
        "regions": len(split.labels),
        "class_counts": {
            str(label): int(np.count_nonzero(split.labels == label)) for label in (-1, 0, 1)
        },
        "fit_weight_sums": {
            str(label): float(split.fit_weights[split.labels == label].sum()) for label in (0, 1)
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    output = args.output.resolve()
    evidence = root / "outputs" / "evaluation" / "task-a"
    if not output.is_relative_to(evidence) or output == evidence:
        parser.error("output must be a new run directory under outputs/evaluation/task-a")
    output.mkdir(parents=True)
    cv2.setNumThreads(1)
    configuration = {
        "fit_budget": 1,
        "seed": SEED,
        "slic": asdict(V3_SLIC),
        "random_forest": dict(RF_PARAMETERS),
        "class_balancing": "exported image-uniform weights with equal class mass on train only",
        "ambiguous": "exclude from fitting; include all pixels in validation scoring",
        "threshold": V3_THRESHOLD,
        "postprocessing": "union of thresholded SLIC regions",
        "usable_min": dict(USABLE_MIN),
        "proposal": {
            "macro_iou_gain_min": PROPOSAL_MIN_IOU_GAIN,
            "usable_gain_min": PROPOSAL_MIN_USABLE_GAIN,
            "allow_losing_hybrid_usable": False,
        },
        "width_bucket_px": {
            "thin_exclusive_max": WIDTH_THIN_PX,
            "wide_inclusive_min": WIDTH_WIDE_PX,
        },
        "short_visible_span_inclusive_max_px": SHORT_VISIBLE_SPAN_PX,
        "occluded": "explicit annotation tag only",
        "profile": "v3-experimental-rf-round1",
    }
    write_json(output / "configuration.json", configuration)
    artifact_manifest = root / "docs" / "team_preparation" / "artifact_manifest.csv"
    bundles = VerifiedBundles(args.archive_dir, artifact_manifest, output / "verified-inputs")
    training, validation, annotations = load_verified_development(bundles)
    leakage = audit_cross_split_images(bundles, training, validation)
    write_json(
        output / "input_manifest.json",
        {
            "code": subprocess.check_output(
                ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
            ).strip(),
            "artifact_index_sha256": sha_file(artifact_manifest),
            "archives": bundles.archives,
            "members": bundles.members,
            "runtime": {
                "python": platform.python_version(),
                "machine": platform.machine(),
                "processor": platform.processor(),
                "numpy": np.__version__,
                "opencv": cv2.__version__,
                "scikit_image": skimage.__version__,
                "scikit_learn": sklearn.__version__,
                "joblib": joblib.__version__,
                "pillow": PIL.__version__,
                "opencv_threads": cv2.getNumThreads(),
            },
            "train": split_summary(training),
            "validation": split_summary(validation),
            "leakage_audit": leakage,
        },
    )
    if leakage["p_hash_flagged_pairs"]:
        raise ValueError(
            "potential development near-duplicate across splits; review before fitting"
        )
    print("Verified 38 train and 14 validation images; beginning the single fit", flush=True)
    start = perf_counter()
    model = fit_random_forest(training)
    fit_seconds = perf_counter() - start
    model_path = output / "trunk-v3-rf.joblib"
    with model_path.open("xb") as stream:
        joblib.dump(model, stream, compress=3)
    model_sha = sha_file(model_path)
    write_json(
        output / "model_manifest.json",
        {
            "artifact": model_path.name,
            "sha256": model_sha,
            "fit_seconds": fit_seconds,
            "input_manifest_sha256": sha_file(output / "input_manifest.json"),
            "config_sha256": sha_file(output / "configuration.json"),
        },
    )
    print(f"Finished fit in {fit_seconds:.2f}s, beginning paired validation", flush=True)

    fitted = load_trusted_v3_model(model_path, sha256=model_sha)
    rows = benchmark(output, bundles.destination, validation, annotations, fitted)
    write_json(output / "per_image.json", rows)
    write_metrics_csv(output / "validation_metrics.csv", rows)
    write_json(output / "summary.json", summarize_benchmark(rows))
    with (output / "checksums.sha256").open("x", encoding="utf-8") as stream:
        for path in sorted(output.rglob("*")):
            if (
                path.is_file()
                and "verified-inputs" not in path.relative_to(output).parts
                and path.name != "checksums.sha256"
            ):
                stream.write(f"{sha_file(path)}  {path.relative_to(output).as_posix()}\n")
    print(f"Evidence saved in {output}", flush=True)


if __name__ == "__main__":
    main()
