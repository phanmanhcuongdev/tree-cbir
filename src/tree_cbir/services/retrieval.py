"""Image query orchestration and an explicitly selected synthetic demo backend."""

import json
import os
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field, replace
from hashlib import sha256
from importlib import import_module
from io import BytesIO
from types import MappingProxyType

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
    ExtractionProfileKind,
    FeatureExtractionResult,
    ImageMetadata,
    RGBImage,
    SegmentationResult,
    SegmentationStatus,
)
from ..preprocessing import preprocess_image
from ..segmentation.context import observe_context
from ..segmentation.root import observe_roots
from ..similarity import RankingProfile, Record, SearchResult, rank, ranking_profile_data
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
class FrozenFitNormalizer:
    """Bridge B's frozen MinMaxFit/NormalizedFeatures API to C's records.

    Supply B's normalize_features function explicitly. This adapter never fits
    data or imports persistence. B retains valid constant dimensions; C excludes
    them from ranking with the frozen active mask, for both queries and gallery.
    """

    fit: object
    ranking_profile: RankingProfile
    normalize_features: Callable
    query_id: str = "query"

    def __post_init__(self):
        if not callable(self.normalize_features) or not self.query_id.strip():
            raise ValueError("a normalization function and query identity are required")
        active = self.ranking_profile.active.copy()
        active.setflags(write=False)
        object.__setattr__(self, "ranking_profile", replace(self.ranking_profile, active=active))
        self._check_fit()

    def _check_fit(self):
        profile = self.ranking_profile
        if (self.fit.feature_profile_id, self.fit.fit_id) != (profile.extractor_id, profile.fit_id):
            raise ValueError("normalization fit and ranking profile are incompatible")
        active = self.fit.active
        if (
            not isinstance(active, np.ndarray)
            or active.shape != (38,)
            or active.dtype != bool
            or np.any(profile.active & ~active)
        ):
            raise ValueError("ranking activates dimensions unsupported by the frozen fit")
        if self.fit.clip_out_of_range is not True:
            raise ValueError("bounded ranking requires a clipping normalization fit")

    def record(self, image_id, normalized):
        """Convert a saved B gallery observation without changing fit semantics."""
        self._check_fit()
        if normalized.fit_id != self.ranking_profile.fit_id:
            raise ValueError("normalized observation uses an incompatible fit")
        values, valid = normalized.values, normalized.valid
        if (
            not isinstance(values, np.ndarray)
            or not isinstance(valid, np.ndarray)
            or values.shape != (38,)
            or valid.shape != (38,)
            or valid.dtype != bool
        ):
            raise ValueError("normalization must return 38 values and boolean validity")
        return Record(
            image_id,
            values.copy(),
            valid & self.ranking_profile.active,
            self.ranking_profile.extractor_id,
            self.ranking_profile.fit_id,
        )

    def __call__(self, extraction: FeatureExtractionResult) -> Record:
        self._check_fit()
        if (
            extraction.profile is None
            or extraction.profile.identity != self.ranking_profile.extractor_id
        ):
            raise ValueError("query extraction and normalization fit are incompatible")
        normalized = self.normalize_features(
            extraction.values.copy(),
            extraction.valid.copy(),
            fit=self.fit,
            feature_profile_id=extraction.profile.identity,
        )
        record = self.record(self.query_id, normalized)
        if np.any(record.valid & ~extraction.valid):
            raise ValueError("normalizer invented valid query dimensions")
        return record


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

    def __call__(self, rgb: RGBImage, *, metadata: ImageMetadata | None = None) -> QueryEvidence:
        extraction = extract_features(
            rgb,
            profile=self.extraction_profile,
            registrations=self.registrations,
            metadata=metadata,
        )
        raw, raw_valid = extraction.values.copy(), extraction.valid.copy()
        try:
            record = replace(self.normalize(extraction))
        except Exception as error:
            raise RuntimeError(f"Không chuẩn hóa được truy vấn ({type(error).__name__}).") from None
        if (record.extractor_id, record.fit_id) != (
            self.extraction_profile.identity,
            self.ranking_profile.fit_id,
        ):
            raise ValueError("normalizer returned an incompatible extractor or fit")
        if np.any(record.valid & ~(raw_valid & self.ranking_profile.active)):
            raise ValueError("normalizer invented valid or inactive query dimensions")
        return QueryEvidence(
            raw,
            raw_valid,
            record,
            dict(extraction.masks),
            extraction.diagnostics,
        )


@dataclass(frozen=True)
class RetrievalBackend:
    """C's read boundary for a supplied production M2/M3 snapshot.

    The team factory supplies accepted providers, B's frozen-fit normalizer,
    complete candidate reads and an image reader. C neither implements SQL nor
    invents normalization parameters. Constructing this object is not release
    approval; data/profile acceptance remains the owner's responsibility.
    """

    query: ExtractorQuery
    records: tuple[Record, ...]
    gallery_id: str
    image_sha256: Mapping[str, str]
    read_image: Callable[[str], bytes]
    allow_experimental: bool = False

    def __post_init__(self):
        if not isinstance(self.query, ExtractorQuery):
            raise ValueError("backend requires a pinned ExtractorQuery")
        if self.query.extraction_profile.kind != ExtractionProfileKind.PRODUCTION and not (
            self.allow_experimental
            and self.query.extraction_profile.kind == ExtractionProfileKind.EXPERIMENTAL
        ):
            raise ValueError("real gallery mode rejects fixture extraction profiles")
        if not self.gallery_id.strip() or not callable(self.read_image):
            raise ValueError("backend requires gallery identity and image reader")
        records = tuple(
            replace(record, normalized=record.normalized.copy(), valid=record.valid.copy())
            for record in self.records
        )
        identifiers = {record.image_id for record in records}
        if not records or len(identifiers) != len(records):
            raise ValueError("expected a nonempty complete gallery with unique IDs")
        hashes = dict(self.image_sha256)
        if set(hashes) != identifiers or any(
            not isinstance(value, str)
            or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)
            for value in hashes.values()
        ):
            raise ValueError("gallery image hashes must cover exactly the candidate IDs")
        profile = self.query.ranking_profile
        if any(
            (record.extractor_id, record.fit_id) != (profile.extractor_id, profile.fit_id)
            for record in records
        ):
            raise ValueError("mixed extractor/fit versions in gallery snapshot")
        for record in records:
            record.normalized.flags.writeable = False
            record.valid.flags.writeable = False
        object.__setattr__(self, "records", records)
        object.__setattr__(self, "image_sha256", MappingProxyType(hashes))

    @property
    def profile(self) -> RankingProfile:
        return self.query.ranking_profile

    def image_bytes(self, image_id: str) -> bytes:
        if image_id not in self.image_sha256:
            raise ValueError("image is outside the published gallery")
        try:
            source = self.read_image(image_id)
        except Exception as error:
            raise RuntimeError(f"Không đọc được ảnh từ kho ({type(error).__name__}).") from None
        if (
            not isinstance(source, bytes)
            or sha256(source).hexdigest() != self.image_sha256[image_id]
        ):
            raise ValueError("gallery image does not match its published SHA-256")
        return source


def backend_from_prepared_gallery(
    batch,
    *,
    registrations: tuple[ComponentRegistration, ...],
    ranking_profile: RankingProfile,
    normalize_features: Callable,
    read_image: Callable[[str], bytes],
    expected_image_sha256: Mapping[str, str],
    expected_manifest_sha256: str,
    allow_experimental: bool = False,
) -> RetrievalBackend:
    """Consume B's complete PreparedGalleryBatch and A's accepted registrations.

    Expected image hashes and manifest digest come from the separately published
    M3 snapshot. This adapter reads no SQL, fits nothing, and grants no release
    approval. Saved normalization is checked against B's frozen-fit operation
    (absolute tolerance 1e-12 for float serialization), never refitted on queries.
    """
    if batch.profile.kind != ExtractionProfileKind.PRODUCTION and not (
        allow_experimental and batch.profile.kind == ExtractionProfileKind.EXPERIMENTAL
    ):
        raise ValueError("gallery adapter requires a production extraction profile, not fixtures")
    if (
        not isinstance(expected_manifest_sha256, str)
        or len(expected_manifest_sha256) != 64
        or any(char not in "0123456789abcdef" for char in expected_manifest_sha256)
        or batch.manifest_sha256 != expected_manifest_sha256
    ):
        raise ValueError("gallery manifest does not match the published snapshot")
    if not batch.manifest_id.strip() or batch.fit.fit_manifest_id != batch.manifest_id:
        raise ValueError("normalization fit belongs to another gallery manifest")
    registrations = tuple(registrations)
    if (
        not registrations
        or not all(isinstance(item, ComponentRegistration) for item in registrations)
        or {item.group for item in registrations} != set(batch.profile.component_versions)
    ):
        raise ValueError("registrations must cover exactly the pinned extraction components")
    normalizer = FrozenFitNormalizer(batch.fit, ranking_profile, normalize_features)
    query = ExtractorQuery(batch.profile, registrations, normalizer.ranking_profile, normalizer)
    expected = dict(expected_image_sha256)
    observed = {}
    records = []
    for item in tuple(batch.observations):
        image = item.image
        if image.split != "gallery" or image.image_id in observed:
            raise ValueError("gallery snapshot requires unique gallery-only observations")
        observed[image.image_id] = image.standardized_sha256
        if image.standardized_sha256 != expected.get(image.image_id):
            raise ValueError("gallery image differs from the published snapshot")
        extraction = replace(
            item.extraction
        )  # Revalidate mutable array shapes/dtypes/finite values.
        if extraction.profile is None or extraction.profile.identity != batch.profile.identity:
            raise ValueError("gallery observation has an incompatible extraction profile")
        record = normalizer.record(image.image_id, item.normalized)
        if np.any(item.normalized.valid & ~extraction.valid):
            raise ValueError("saved normalization invented valid gallery dimensions")
        recalculated = normalizer(extraction)
        if not np.array_equal(record.valid, recalculated.valid) or not np.allclose(
            record.normalized, recalculated.normalized, rtol=0, atol=1e-12
        ):
            raise ValueError("saved normalized values do not match the frozen gallery fit")
        records.append(record)
    if observed != expected:
        raise ValueError("gallery snapshot is incomplete against the published image manifest")
    snapshot_digest = sha256(
        json.dumps(
            {
                "manifest": expected_manifest_sha256,
                "extractor": batch.profile.identity,
                "fit": batch.fit.fit_id,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    return RetrievalBackend(
        query,
        tuple(records),
        f"{batch.manifest_id}:{snapshot_digest}",
        expected,
        read_image,
        allow_experimental=allow_experimental,
    )


def load_backend(spec: str | None = None) -> RetrievalBackend | None:
    """Load an explicitly configured local factory; no fixture/SQL fallback."""
    spec = os.environ.get("TREE_CBIR_BACKEND", "") if spec is None else spec
    if not spec:
        return None
    module, separator, factory = spec.partition(":")
    if (
        not separator
        or not factory.isidentifier()
        or not all(p.isidentifier() for p in module.split("."))
    ):
        raise ValueError("backend setting must be a local module:factory")
    try:
        backend = getattr(import_module(module), factory)()
    except Exception as error:
        # Do not render connection strings, credentials or internal exception text.
        raise RuntimeError(f"Không tải được kho ảnh M2/M3 ({type(error).__name__}).") from None
    if not isinstance(backend, RetrievalBackend):
        raise ValueError("backend factory must return RetrievalBackend")
    return backend


def retrieve(source, *, extract, gallery, profile):
    if extract is None or gallery is None or profile is None:
        raise RuntimeError("Thiếu bộ trích xuất M2 hoặc kho ảnh và cấu hình chuẩn hóa M3.")
    image = preprocess_image(source)
    evidence = (
        extract(image.rgb, metadata=image.metadata)
        if isinstance(extract, ExtractorQuery)
        else extract(image.rgb)
    )
    return image.rgb, evidence, rank(evidence.record, gallery, profile)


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
            **ranking_profile_data(profile),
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
