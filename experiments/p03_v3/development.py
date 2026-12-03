"""Read the published development split and verify its archive provenance."""

import csv
import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from hashlib import file_digest, sha256
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import cv2
import numpy as np
from numpy.typing import NDArray

from tree_cbir.models import RGBImage
from tree_cbir.preprocessing import preprocess_image
from tree_cbir.segmentation.annotations import (
    TrunkAnnotation,
    load_canonical_annotation_file,
    load_legacy_strip_file,
)
from tree_cbir.segmentation.region_features import FEATURE_SPECS
from tree_cbir.segmentation.superpixel_labels import LabelPolicy
from tree_cbir.segmentation.trunk_v3 import V3_SLIC
from tree_cbir.services.trunk_dataset import UNUSABLE_IMAGES

_ARCHIVES = {
    "DATA-STD": "data-std-507.zip",
    "P03-DEV": "p03-development-evidence-r2.zip",
    "P03-FEATURES": "p03-v3-train-val-features.zip",
}
_REFERENCE = "outputs/trunk/p03_2_v2/references"
_V3 = "outputs/trunk/p03_final/01_dataset_features"
_DEV_FILES = tuple(f"{_REFERENCE}/{key}.json" for key in "ABC") + tuple(
    f"{_V3}/{name}"
    for name in (
        "corrected_annotations.json",
        "new_dev_annotations.json",
        "feature_schema.json",
        "dataset_split_summary.json",
        "superpixel_oracle_results.csv",
    )
)
_FEATURE_FILES = (f"{_V3}/train_features.npz", f"{_V3}/validation_features.npz")
# Published V3 Prompt 1/5 development assignments. The rest of the new labels are train.
_NEW_VALIDATION = {"398.jpg", "418.jpg"}
_FEATURE_NAMES = tuple(spec.name for spec in FEATURE_SPECS)


@dataclass(frozen=True)
class RegionSplit:
    role: str
    features: NDArray[np.float64]
    labels: NDArray[np.int8]
    image_ids: NDArray[np.str_]
    region_ids: NDArray[np.int32]
    region_areas: NDArray[np.int64]
    overlaps: NDArray[np.float64]
    fit_weights: NDArray[np.float64]

    def __post_init__(self) -> None:
        n = self.labels.size
        if self.features.shape != (n, len(_FEATURE_NAMES)) or not np.isfinite(self.features).all():
            raise ValueError("invalid 96-descriptor region matrix")
        if any(
            array.shape != (n,)
            for array in (
                self.labels,
                self.image_ids,
                self.region_ids,
                self.region_areas,
                self.overlaps,
                self.fit_weights,
            )
        ):
            raise ValueError("region annotations and weights must align with every feature row")
        expected_labels = np.select(
            [self.overlaps >= 0.80, self.overlaps <= 0.20],
            [1, 0],
            default=-1,
        )
        labeled = self.labels != -1
        if (
            not np.isfinite(self.overlaps).all()
            or np.any((self.overlaps < 0) | (self.overlaps > 1))
            or not np.array_equal(self.labels, expected_labels)
            or np.any(self.region_areas <= 0)
            or not np.isfinite(self.fit_weights).all()
            or np.any(self.fit_weights[labeled] <= 0)
            or np.any(self.fit_weights[~labeled] != 0)
        ):
            raise ValueError("invalid region labels, areas, overlaps or fit weights")
        for name in self.names:
            if re.fullmatch(r"[0-9]+\.jpg", name) is None:
                raise ValueError("unexpected development image ID")
            rows = self.image_ids == name
            if not np.array_equal(self.region_ids[rows], np.arange(rows.sum())):
                raise ValueError("region IDs must be unique and ordered within each image")

    @property
    def names(self) -> set[str]:
        return set(self.image_ids.tolist())


def read_region_split(path: Path, role: str) -> RegionSplit:
    if role not in ("train", "val"):
        raise ValueError("only verified development splits are allowed")
    with np.load(path, allow_pickle=False) as archive:
        if tuple(archive["feature_names"]) != _FEATURE_NAMES:
            raise ValueError("exported region feature names/order differ from runtime")
        if archive["split"].shape != archive["y"].shape or not np.all(archive["split"] == role):
            raise ValueError("feature export contains regions outside the requested split")
        return RegionSplit(
            role,
            archive["X"],
            archive["y"],
            archive["image_id"],
            archive["superpixel_id"],
            archive["region_area"],
            archive["overlap"],
            archive["sample_weight_image_class_balanced"],
        )


def sha_file(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


class VerifiedBundles:
    """Restore the requested development members after archive and member checks."""

    def __init__(self, archive_dir: Path, manifest_path: Path, destination: Path) -> None:
        with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
            manifest = list(csv.DictReader(stream))
        self.archive_dir = archive_dir
        self.destination = destination.resolve()
        self.archive_index = {row["artifact_id"]: row for row in manifest if not row["bundle_id"]}
        self.member_index = {
            (row["bundle_id"], row["restore_destination"]): row
            for row in manifest
            if row["bundle_id"]
        }
        self.archives: dict[str, str] = {}
        self.members: dict[str, str] = {}

    def restore(self, bundle: str, members: Iterable[str]) -> None:
        archive_path = self.archive_dir / _ARCHIVES[bundle]
        record = self.archive_index[bundle]
        digest = sha_file(archive_path)
        if digest != record["sha256"] or archive_path.stat().st_size != int(record["size_bytes"]):
            raise ValueError(f"development archive SHA-256/size mismatch: {bundle}")
        self.archives[bundle] = digest
        with ZipFile(archive_path) as archive:
            for member in members:
                relative = PurePosixPath(member)
                target = self.destination / relative
                if (
                    relative.is_absolute()
                    or ".." in relative.parts
                    or "\\" in member
                    or ":" in member
                    or not target.resolve().is_relative_to(self.destination)
                ):
                    raise ValueError("unsafe development destination")
                metadata = self.member_index[bundle, member]
                payload = archive.read(member)
                member_sha = sha256(payload).hexdigest()
                if member_sha != metadata["sha256"] or len(payload) != int(metadata["size_bytes"]):
                    raise ValueError(f"development member SHA-256/size mismatch: {member}")
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as stream:
                    stream.write(payload)
                self.members[member] = member_sha


def _load_development_annotations(
    root: Path,
) -> tuple[dict[str, TrunkAnnotation], set[str], set[str]]:
    old = {}
    for group, width, height in (("A", 384, 512), ("B", 192, 256), ("C", 192, 256)):
        old[group] = load_legacy_strip_file(
            root / f"{_REFERENCE}/{group}.json",
            source_group=f"legacy_{group}",
            coord_width=width,
            coord_height=height,
            multi_strip=group != "A",
        )
    corrected = load_canonical_annotation_file(
        root / f"{_V3}/corrected_annotations.json",
        source_group="corrected",
        quality_status="CORRECTED",
    )
    new = load_canonical_annotation_file(
        root / f"{_V3}/new_dev_annotations.json",
        source_group="new_dev",
        quality_status="ACCEPTED",
    )
    cohorts = [set(old[group]) for group in "ABC"] + [set(new)]
    if sum(map(len, cohorts)) != len(set().union(*cohorts)) or not _NEW_VALIDATION <= new.keys():
        raise ValueError("historical development cohorts do not match the published assignment")
    train = (
        old["A"].keys() | old["C"].keys() | (new.keys() - _NEW_VALIDATION)
    ) - UNUSABLE_IMAGES.keys()
    validation = old["B"].keys() | _NEW_VALIDATION
    records = {**old["A"], **old["B"], **old["C"], **new, **corrected}
    return {name: records[name] for name in train | validation}, train, validation


def load_verified_development(
    bundles: VerifiedBundles,
) -> tuple[RegionSplit, RegionSplit, dict[str, TrunkAnnotation]]:
    bundles.restore("P03-DEV", _DEV_FILES)
    bundles.restore("P03-FEATURES", _FEATURE_FILES)
    root = bundles.destination
    schema = json.loads((root / f"{_V3}/feature_schema.json").read_text(encoding="utf-8"))
    if (
        schema["features"] != [asdict(spec) for spec in FEATURE_SPECS]
        or schema["selected_slic_config"] != asdict(V3_SLIC)
        or schema["label_policy"] != asdict(LabelPolicy())
    ):
        raise ValueError("frozen V3 region schema, SLIC configuration or label policy differs")
    annotations, train_names, validation_names = _load_development_annotations(root)
    train, validation = (
        read_region_split(root / relative, role)
        for relative, role in zip(_FEATURE_FILES, ("train", "val"), strict=True)
    )
    if (
        train.names != train_names
        or validation.names != validation_names
        or train.names & validation.names
        or (len(train_names), len(validation_names)) != (38, 14)
    ):
        raise ValueError("image-level NPZ splits differ from the frozen development cohorts")
    bundles.restore("DATA-STD", (f"data/standardized/{name}" for name in sorted(annotations)))
    return train, validation, annotations


def image_path(root: Path, name: str) -> Path:
    return root / "data" / "standardized" / name


def read_rgb(root: Path, name: str) -> RGBImage:
    return preprocess_image(image_path(root, name), name).rgb


def _perceptual_bits(rgb: RGBImage) -> NDArray[np.bool_]:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    scaled = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    coeffs = cv2.dct(scaled)[:8, :8].ravel()[1:]
    return coeffs > np.median(coeffs)


def audit_cross_split_images(
    bundles: VerifiedBundles,
    train: RegionSplit,
    validation: RegionSplit,
) -> dict[str, object]:
    file_groups = {
        name: bundles.members[f"data/standardized/{name}"]
        for name in train.names | validation.names
    }
    pixel_groups, hashes = {}, {}
    for name in sorted(file_groups):
        rgb = read_rgb(bundles.destination, name)
        pixel_groups[name] = sha256(rgb.tobytes()).hexdigest()
        hashes[name] = _perceptual_bits(rgb)
    near = []
    distance_min = 63
    for left in sorted(train.names):
        for right in sorted(validation.names):
            if file_groups[left] == file_groups[right] or pixel_groups[left] == pixel_groups[right]:
                raise ValueError("duplicate file or canonical image appears across splits")
            distance = int(np.count_nonzero(hashes[left] != hashes[right]))
            distance_min = min(distance_min, distance)
            if distance <= 6:
                near.append({"train": left, "validation": right, "p_hash_distance": distance})
    return {
        "image_id_overlap": 0,
        "region_identity_overlap": 0,
        "exact_file_duplicates_across_splits": 0,
        "canonical_RGB_duplicates_across_splits": 0,
        "p_hash_screen_bits": 63,
        "p_hash_flag_distance_max": 6,
        "p_hash_min_cross_split_distance": distance_min,
        "p_hash_flagged_pairs": near,
    }
