"""Image query orchestration and an explicitly selected synthetic demo backend."""

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, replace
from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw

from ..component_contracts import (
    ComponentSegmentation,
    Measurement,
    MeasurementQuality,
    TrunkGeometry,
)
from ..config import CONTEXT, FEATURE_GROUP_SLICES, ROOT, FeatureGroup
from ..extractor import ComponentRegistration, extract_features
from ..features.context import ContextConfig, HSVBand, measure_context_features
from ..features.root import RootMeasurementConfig, measure_root_features
from ..models import (
    AlgorithmVersion,
    ComponentState,
    ExtractionProfile,
    FeatureExtractionResult,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)
from ..preprocessing import preprocess_image
from ..segmentation.context import observe_context
from ..segmentation.root import observe_roots
from ..similarity import RankingProfile, Record, SearchResult, rank
from ..utils.color import rgb_to_gray
from ..utils.edges import canny


@dataclass
class QueryEvidence:
    raw: np.ndarray
    raw_valid: np.ndarray
    record: Record
    masks: dict
    diagnostics: Mapping = field(default_factory=dict)


@dataclass(frozen=True)
class ExtractorQuery:
    """Adapt A's pinned extractor to B's supplied frozen-fit normalizer.

    The normalizer returns a Record using the gallery fit. This adapter never
    fits query data or performs SQL. Production requires production providers;
    the orchestrator and identity checks reject fixture/profile substitution.
    """

    extraction_profile: ExtractionProfile
    registrations: tuple[ComponentRegistration, ...]
    ranking_profile: RankingProfile
    normalize: Callable[[FeatureExtractionResult], Record]

    def __post_init__(self):
        if self.extraction_profile.identity != self.ranking_profile.extractor_id:
            raise ValueError("incompatible extraction and ranking profiles")
        if not callable(self.normalize):
            raise ValueError("a frozen-fit normalizer is required")
        registrations = tuple(self.registrations)
        if len({item.group for item in registrations}) != len(registrations):
            raise ValueError("duplicate component registration")
        for item in registrations:
            if (
                item.kind != self.extraction_profile.kind
                or self.extraction_profile.component_versions.get(item.group) != item.version
            ):
                raise ValueError("incompatible component registration")
        object.__setattr__(self, "registrations", registrations)

    def __call__(self, rgb: RGBImage) -> QueryEvidence:
        extraction = extract_features(
            rgb, profile=self.extraction_profile, registrations=self.registrations
        )
        record = replace(self.normalize(extraction))
        if (record.extractor_id, record.fit_id) != (
            self.extraction_profile.identity,
            self.ranking_profile.fit_id,
        ):
            raise ValueError("normalizer returned an incompatible extractor or fit")
        if np.any(record.valid & ~(extraction.valid & self.ranking_profile.active)):
            raise ValueError("normalizer invented valid or inactive query dimensions")
        return QueryEvidence(
            extraction.values,
            extraction.valid,
            record,
            dict(extraction.masks),
            extraction.diagnostics,
        )


def retrieve(source, *, extract, gallery, profile):
    if extract is None or gallery is None or profile is None:
        raise RuntimeError("Thiếu bộ trích xuất M2 hoặc kho ảnh và cấu hình chuẩn hóa M3.")
    rgb = preprocess_image(source).rgb
    evidence = extract(rgb)
    return rgb, evidence, rank(evidence.record, gallery, profile)


def build_query_trace(evidence: QueryEvidence, result: SearchResult, profile: RankingProfile):
    """Return finite JSON-compatible operands and scores without image/mask bytes."""
    query_coverage = sum(
        weight
        * np.count_nonzero(profile.active[sl] & evidence.record.valid[sl])
        / np.count_nonzero(profile.active[sl])
        for sl, weight in zip(FEATURE_GROUP_SLICES.values(), profile.weights, strict=True)
        if np.count_nonzero(profile.active[sl])
    )
    return {
        "ranking": {
            "profile": profile.profile_id,
            "extractor": profile.extractor_id,
            "fit": profile.fit_id,
            "active": profile.active.tolist(),
            "weights": list(profile.weights),
            "min_query_coverage": profile.min_query_coverage,
            "min_pair_coverage": profile.min_pair_coverage,
        },
        "query": {
            "raw": evidence.raw.tolist(),
            "raw_valid": evidence.raw_valid.tolist(),
            "normalized": evidence.record.normalized.tolist(),
            "scoring_valid": evidence.record.valid.tolist(),
            "weighted_coverage": float(query_coverage),
            "mask_pixels": {name: int(mask.sum()) for name, mask in evidence.masks.items()},
        },
        **asdict(result),
    }


# Explicit fixture-only adapter with a documented palette and analytic measurements.
# All fit statistics come from the fixture gallery. Uploaded queries reuse this fit.
_SKY, _GROUND, _TRUNK, _LEAF, _ROOT = (
    (160, 205, 230),
    (130, 105, 65),
    (89, 57, 36),
    (39, 139, 71),
    (115, 72, 40),
)
_VERSION = AlgorithmVersion("fixture-palette", "2", "fixture-only")
_CONTEXT = ContextConfig(
    "fixture-colors-v1",
    {
        "green": HSVBand((70, 160), (0.2, 1), (0.1, 1)),
        "brown": HSVBand((10, 60), (0.2, 1), (0.1, 0.8)),
        "gray": HSVBand((0, 360), (0, 0.1), (0, 0.8)),
        "white": HSVBand((0, 360), (0, 0.1), (0.9, 1)),
        "blue": HSVBand((180, 260), (0.1, 1), (0.2, 1)),
    },
    1,
    50,
    150,
    20,
)


def fixture_png(size):
    image = Image.new("RGB", (768, 1024), _SKY)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 800, 767, 1023), fill=_GROUND)
    draw.ellipse((32, 60, 32 + 2 * size, 75 + size), fill=(255, 255, 255))
    draw.rectangle((384 - size, 440, 384 + size, 814), fill=_TRUNK)
    draw.ellipse((180 - size, 120, 588 + size, 560 + size), fill=_LEAF)
    draw.rectangle((384 - 3 * size, 815, 384 + 3 * size, 820), fill=_ROOT)
    stream = BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def _fixture_measure(rgb):
    masks = {
        name: np.all(rgb == color, axis=2)
        for name, color in (
            ("trunk", _TRUNK),
            ("canopy", _LEAF),
            ("root", _ROOT),
            ("ground", _GROUND),
            ("background", _SKY),
        )
    }
    masks["background"] |= np.all(rgb == 255, axis=2)
    if (
        not all(m.any() for m in masks.values())
        or sum(int(m.sum()) for m in masks.values()) != rgb.shape[0] * rgb.shape[1]
    ):
        raise ValueError("Chế độ mẫu chỉ hỗ trợ ảnh PNG cây tổng hợp của demo.")
    # The synthetic canopy ROI is the first 650 rows (all generated crowns lie inside).
    trunk_x = np.nonzero(masks["trunk"])[1]
    raw = np.zeros(38)
    valid = np.zeros(38, dtype=bool)
    raw[[4, 9]] = np.ptp(trunk_x) / 768, masks["canopy"][:650].mean()
    valid[[4, 9]] = True
    state = ComponentState(SegmentationStatus.RELIABLE, version=_VERSION)
    measured = MeasurementQuality.MEASURED
    roi = np.zeros_like(masks["root"])
    roi[795:845, 220:550] = True
    lower = np.zeros_like(roi)
    lower[800:] = True
    stem = ComponentSegmentation(
        FeatureGroup.TRUNK,
        state,
        SegmentationResult({"trunk": masks["trunk"]}),
        TrunkGeometry(
            base=Measurement((384, 814), measured),
            width=Measurement(float(np.ptp(trunk_x)), measured),
        ),
    )
    root = observe_roots(
        masks["root"], roi, state=state, roi_quality=measured, roi_source="fixture"
    )
    tree = {
        FeatureGroup.TRUNK: stem,
        FeatureGroup.ROOT: root,
        FeatureGroup.CANOPY: ComponentSegmentation(
            FeatureGroup.CANOPY, state, SegmentationResult({"canopy": masks["canopy"]})
        ),
        FeatureGroup.BRANCH: ComponentSegmentation(
            FeatureGroup.BRANCH,
            ComponentState(SegmentationStatus.CONFIRMED_ABSENT, version=_VERSION),
            SegmentationResult({"branch": np.zeros_like(roi)}),
        ),
    }
    context = observe_context(
        lower, tree, version=_VERSION, roi_source="fixture", roi_reliable=True
    )
    roots = measure_root_features(
        root, stem, canny(rgb_to_gray(rgb), 50, 150), RootMeasurementConfig(0.25, 1)
    )
    surroundings = measure_context_features(rgb, context, _CONTEXT)
    for sl, group in ((ROOT, roots), (CONTEXT, surroundings)):
        raw[sl], valid[sl] = group.values, group.valid
    masks.update(context.result.masks)
    masks["root_roi"] = roi
    return raw, valid, masks


class FixtureGallery:
    def __init__(self):
        entries = []
        self.images = {}
        for size in (10, 16, 22, 28, 34, 40, 46):
            image_id = f"tree-{size:02d}"
            self.images[image_id] = fixture_png(size)
            raw, valid, _ = _fixture_measure(preprocess_image(self.images[image_id]).rgb)
            entries.append((image_id, raw, valid))
        rows = np.ma.array(
            np.stack([raw for _, raw, _ in entries]),
            mask=~np.stack([valid for _, _, valid in entries]),
        )
        self.minimum = rows.min(axis=0).filled(0)
        self.span = rows.max(axis=0).filled(0) - self.minimum
        self.profile = RankingProfile(
            "fixture-a22-v1",
            "fixture-palette-v2",
            "fixture-fit-v2",
            self.span > 0,
            (0.45, 0.4, 0, 0.10, 0.05),
            0.4,
            0.4,
        )
        self.records = [self.record(image_id, raw, valid) for image_id, raw, valid in entries]

    def record(self, image_id, raw, valid):
        active = self.profile.active & valid
        z = np.zeros(38)
        z[active] = np.clip((raw[active] - self.minimum[active]) / self.span[active], 0, 1)
        return Record(image_id, z, active.copy(), self.profile.extractor_id, self.profile.fit_id)

    def extract(self, rgb):
        raw, valid, masks = _fixture_measure(rgb)
        return QueryEvidence(raw, valid, self.record("query", raw, valid), masks)
