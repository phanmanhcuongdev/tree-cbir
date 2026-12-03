from pathlib import Path
from runpy import run_path

import pytest

from tree_cbir.services.retrieval import FixtureGallery, fixture_png, retrieve


@pytest.fixture(scope="module")
def gallery():
    return FixtureGallery()


def test_query_against_fixture_gallery(gallery):
    rgb, query, result = retrieve(
        fixture_png(25), extract=gallery.extract, gallery=gallery.records, profile=gallery.profile
    )
    assert rgb.shape == (1024, 768, 3)
    assert len(result.matches) == 5 and result.eligible_count == 7
    assert set(m.image_id for m in result.matches[:2]) == {"tree-22", "tree-28"}
    assert query.raw_valid[20:38].all()
    assert query.record.valid[34]
    assert query.raw[34] > 0
    assert set(query.masks) == {
        "trunk",
        "canopy",
        "root",
        "ground",
        "background",
        "lower_roi",
        "root_roi",
    }
    assert result.matches[0].score == pytest.approx(
        1 - sum(g.contribution for g in result.matches[0].groups)
    )


def test_unavailable_and_invalid_upload(gallery):
    with pytest.raises(RuntimeError, match="M2"):
        retrieve(b"", extract=None, gallery=None, profile=None)
    with pytest.raises(ValueError, match="decode"):
        retrieve(
            b"invalid png",
            extract=gallery.extract,
            gallery=gallery.records,
            profile=gallery.profile,
        )


def test_fixture_evaluation_counts_missing_slots():
    runner = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    metric = runner["evaluate_five"]
    assert metric(["a", "b"], {"a", "z"}) == {"precision_at_5": 0.2, "recall_at_5": 0.5}
    assert metric([], set())["recall_at_5"] is None


def test_query_trace_is_finite_json_and_reconstructs_scores(gallery):
    import json

    from tree_cbir.services.retrieval import build_query_trace

    _, evidence, result = retrieve(
        fixture_png(25), extract=gallery.extract, gallery=gallery.records, profile=gallery.profile
    )
    trace = json.loads(
        json.dumps(build_query_trace(evidence, result, gallery.profile), allow_nan=False)
    )
    assert len(trace["query"]["raw"]) == 38 and len(trace["query"]["scoring_valid"]) == 38
    assert trace["ranking"]["fit"] == gallery.profile.fit_id
    assert 0 <= trace["query"]["weighted_coverage"] <= 1
    for match in trace["matches"]:
        assert match["score"] == pytest.approx(
            1 - sum(group["contribution"] for group in match["groups"])
        )


def extractor_backend(scene, *, normalizer_override=None):
    """Two explicit fixture producers; normalization is a read double owned here."""
    import numpy as np

    from tree_cbir.component_contracts import ComponentResult
    from tree_cbir.config import FEATURE_GROUP_SLICES, FEATURE_IDS
    from tree_cbir.extractor import ComponentRegistration
    from tree_cbir.models import ExtractionProfile, ExtractionProfileKind
    from tree_cbir.services.retrieval import ExtractorQuery
    from tree_cbir.similarity import RankingProfile, Record

    def producer(observation, position):
        ids = FEATURE_IDS[FEATURE_GROUP_SLICES[observation.group]]
        values = np.zeros(len(ids))
        valid = np.zeros(len(ids), dtype=bool)
        values[position], valid[position] = 0.5, True
        return ComponentRegistration(
            observation.group,
            observation.state.version,
            ExtractionProfileKind.FIXTURE,
            lambda rgb, inputs: ComponentResult(observation, ids, values, valid),
        )

    registrations = (producer(scene.trunk, 4), producer(scene.canopy, 0))
    extraction = ExtractionProfile(
        "query-orchestrator-fixture",
        "1",
        ExtractionProfileKind.FIXTURE,
        {item.group: item.version for item in registrations},
    )
    active = np.zeros(38, dtype=bool)
    active[[4, 9]] = True
    ranking = RankingProfile(
        "query-fixture-ranking",
        extraction.identity,
        "frozen-gallery-fit",
        active,
        (0.5, 0.5, 0, 0, 0),
        1,
        1,
    )

    def normalize(result):
        # The double reuses a fixed [0, 1] gallery fit; it never fits this query.
        return Record(
            "query", result.values.copy(), result.valid.copy(), extraction.identity, ranking.fit_id
        )

    return ExtractorQuery(extraction, registrations, ranking, normalizer_override or normalize)


def test_query_uses_pinned_a_extractor_and_frozen_fit(synthetic_tree_factory):
    from io import BytesIO

    import numpy as np
    from PIL import Image

    from tree_cbir.similarity import Record

    scene = synthetic_tree_factory()
    backend = extractor_backend(scene)
    gallery = [
        Record(
            f"candidate-{i}",
            np.full(38, i / 10),
            backend.ranking_profile.active.copy(),
            backend.extraction_profile.identity,
            backend.ranking_profile.fit_id,
        )
        for i in range(6)
    ]
    source = BytesIO()
    Image.fromarray(scene.rgb).save(source, format="PNG")
    _, evidence, result = retrieve(
        source.getvalue(), extract=backend, gallery=gallery, profile=backend.ranking_profile
    )
    assert [item.image_id for item in result.matches] == [
        "candidate-5",
        "candidate-4",
        "candidate-3",
        "candidate-2",
        "candidate-1",
    ]
    assert result.matches[0].score == 1
    assert evidence.record.extractor_id == backend.extraction_profile.identity
    assert evidence.record.fit_id == "frozen-gallery-fit"
    assert evidence.raw_valid[[4, 9]].all() and evidence.raw_valid.sum() == 2
    assert "root" in evidence.diagnostics  # Missing dependencies remain explicit.


def test_frozen_b_fit_adapter_masks_constants_for_query_and_gallery(synthetic_tree_factory):
    from types import SimpleNamespace

    import numpy as np

    from tree_cbir.services.retrieval import ExtractorQuery, FrozenFitNormalizer

    scene = synthetic_tree_factory()
    query = extractor_backend(scene)
    # Match B's API: a supported constant is valid, but not active for ranking.
    active = np.ones(38, dtype=bool)
    active[0] = False
    fit = SimpleNamespace(
        feature_profile_id=query.extraction_profile.identity,
        fit_id=query.ranking_profile.fit_id,
        active=active,
        clip_out_of_range=True,
    )
    calls = []

    def normalize(values, valid, *, fit, feature_profile_id):
        calls.append((fit, feature_profile_id, valid.copy()))
        supported = valid.copy()
        supported[0] = True  # B retains supported constant validity.
        values[:] = 0  # A supplied normalizer cannot overwrite the raw trace.
        return SimpleNamespace(values=values, valid=supported, fit_id=fit.fit_id)

    adapter = FrozenFitNormalizer(fit, query.ranking_profile, normalize)
    wired = ExtractorQuery(
        query.extraction_profile, query.registrations, query.ranking_profile, adapter
    )
    evidence = wired(scene.rgb)
    assert len(calls) == 1 and calls[0][0] is fit
    assert evidence.raw[4] == 0.5 and evidence.record.normalized[4] == 0
    assert evidence.record.valid[[4, 9]].all() and evidence.record.valid.sum() == 2
    supported = np.ones(38, dtype=bool)
    saved = SimpleNamespace(values=np.zeros(38), valid=supported, fit_id=fit.fit_id)
    candidate = adapter.record("gallery-image", saved)
    np.testing.assert_array_equal(candidate.valid, query.ranking_profile.active)
    assert supported.all()  # Converting C's view never changes B's saved validity.
    saved.values[4] = 1
    assert candidate.normalized[4] == 0
    query.ranking_profile.active[4] = False
    assert adapter.ranking_profile.active[4]  # Configuration is snapshotted.


def test_frozen_b_fit_adapter_rejects_wrong_fit_and_unbounded_policy(synthetic_tree_factory):
    from dataclasses import replace
    from types import SimpleNamespace

    import numpy as np

    from tree_cbir.services.retrieval import FrozenFitNormalizer

    query = extractor_backend(synthetic_tree_factory())
    fit = SimpleNamespace(
        feature_profile_id=query.extraction_profile.identity,
        fit_id=query.ranking_profile.fit_id,
        active=query.ranking_profile.active.copy(),
        clip_out_of_range=True,
    )
    for change, message in [
        ({"fit_id": "stale"}, "incompatible"),
        ({"feature_profile_id": "stale"}, "incompatible"),
        ({"clip_out_of_range": False}, "clipping"),
        ({"active": np.zeros(38, dtype=bool)}, "unsupported"),
    ]:
        with pytest.raises(ValueError, match=message):
            FrozenFitNormalizer(
                SimpleNamespace(**(vars(fit) | change)), query.ranking_profile, lambda *a, **k: None
            )
    adapter = FrozenFitNormalizer(fit, query.ranking_profile, lambda *a, **k: None)
    saved = SimpleNamespace(values=np.zeros(38), valid=np.ones(38, dtype=bool), fit_id="stale")
    with pytest.raises(ValueError, match="incompatible"):
        adapter.record("gallery-image", saved)
    with pytest.raises(ValueError, match="extraction"):
        adapter(SimpleNamespace(profile=replace(query.extraction_profile, name="other")))
    fit.fit_id = "mutated-after-construction"
    with pytest.raises(ValueError, match="incompatible"):
        adapter.record("gallery-image", saved)


def test_query_adapter_rejects_mixed_profiles_and_normalizer_validity(synthetic_tree_factory):
    from dataclasses import replace

    import numpy as np

    from tree_cbir.models import ExtractionProfileKind
    from tree_cbir.similarity import Record

    scene = synthetic_tree_factory()
    backend = extractor_backend(scene)
    with pytest.raises(ValueError, match="profiles"):
        replace(backend, ranking_profile=replace(backend.ranking_profile, extractor_id="stale"))
    production = replace(backend.extraction_profile, kind=ExtractionProfileKind.PRODUCTION)
    with pytest.raises(ValueError, match="registration"):
        replace(
            backend,
            extraction_profile=production,
            ranking_profile=replace(backend.ranking_profile, extractor_id=production.identity),
        )
    for fit, valid, message in [
        ("stale", backend.ranking_profile.active.copy(), "incompatible"),
        (backend.ranking_profile.fit_id, np.ones(38, dtype=bool), "invented"),
    ]:
        wrong = lambda result: Record(  # noqa: E731
            "query", np.zeros(38), valid, backend.extraction_profile.identity, fit
        )
        with pytest.raises(ValueError, match=message):
            replace(backend, normalize=wrong)(scene.rgb)


def test_evaluation_keeps_failures_and_unjudged_cases_in_denominators(gallery):
    runner = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    case = runner["EvaluationCase"]
    report = runner["evaluate_queries"](
        [
            case("query-25", fixture_png(25), frozenset({"tree-22", "tree-28"})),
            case("unreadable", b"invalid", frozenset({"tree-22"})),
            case("unjudged", fixture_png(26)),
        ],
        extract=gallery.extract,
        gallery=iter(gallery.records),
        profile=gallery.profile,
    )
    assert report["queries"] == 3 and report["completed"] == 2 and report["failures"] == 1
    assert report["completion_rate"] == pytest.approx(2 / 3)
    assert report["precision_at_5"] == {"mean": 0.2, "count": 2}
    assert report["recall_at_5"] == {"mean": 0.5, "count": 2}
    assert report["successful_precision_at_5"] == {"mean": 0.4, "count": 1}
    assert report["results"][2]["precision_at_5"] is None
    assert report["results"][1]["status"] == "failed"
    assert not report["hash_separation_verified"]
    assert report["latency_seconds"]["count"] == 3


def test_evaluation_rejects_leakage_and_partial_judgments_are_unavailable(gallery):
    from hashlib import sha256

    runner = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    case, evaluate, metric = (
        runner[key] for key in ("EvaluationCase", "evaluate_queries", "evaluate_five")
    )
    assert metric(["a", "unjudged"], {"a"}, judged={"a"}) == {
        "precision_at_5": None,
        "recall_at_5": None,
    }
    assert metric(["a"], {"a"}, judged={"a"}) == {"precision_at_5": 0.2, "recall_at_5": None}
    assert metric(["a"], {"a"}, judged={"a"}, relevant_total=4)["recall_at_5"] == 0.25
    source = fixture_png(25)
    for cases, hashes, message in [
        ([case("tree-22", source)], None, "ID leakage"),
        ([case("q1", source), case("q2", source)], None, "duplicate query image"),
        ([case("q1", source)], {sha256(source).hexdigest()}, "hash leakage"),
        ([case("q1", source, frozenset({"outside"}))], None, "outside the gallery"),
    ]:
        with pytest.raises(ValueError, match=message):
            evaluate(
                cases,
                extract=gallery.extract,
                gallery=gallery.records,
                profile=gallery.profile,
                gallery_hashes=hashes,
            )


def production_shaped_backend(scene):
    """Synthetic test double for the production boundary, not an accepted M2/M3."""
    from dataclasses import replace
    from hashlib import sha256

    import numpy as np

    from tree_cbir.models import ExtractionProfileKind
    from tree_cbir.services.retrieval import RetrievalBackend
    from tree_cbir.similarity import Record

    original = extractor_backend(scene)
    profile = replace(original.extraction_profile, kind=ExtractionProfileKind.PRODUCTION)
    ranking = replace(original.ranking_profile, extractor_id=profile.identity)

    def normalize(extraction):
        return Record(
            "query",
            extraction.values.copy(),
            extraction.valid.copy(),
            profile.identity,
            ranking.fit_id,
        )

    query = replace(
        original,
        extraction_profile=profile,
        ranking_profile=ranking,
        registrations=tuple(
            replace(r, kind=ExtractionProfileKind.PRODUCTION) for r in original.registrations
        ),
        normalize=normalize,
    )
    records = tuple(
        Record(
            f"candidate-{i}",
            np.full(38, i / 10),
            ranking.active.copy(),
            profile.identity,
            ranking.fit_id,
        )
        for i in range(6)
    )
    images = {record.image_id: fixture_png(10 + i) for i, record in enumerate(records)}
    return RetrievalBackend(
        query,
        records,
        "production-shaped-test-double",
        {key: sha256(value).hexdigest() for key, value in images.items()},
        images.__getitem__,
    )


def test_backend_snapshot_rejects_fixtures_mixed_versions_and_wrong_image(synthetic_tree_factory):
    from dataclasses import replace

    from tree_cbir.services.retrieval import RetrievalBackend

    scene = synthetic_tree_factory()
    backend = production_shaped_backend(scene)
    assert backend.image_bytes("candidate-0") == fixture_png(10)
    with pytest.raises(ValueError, match="fixture"):
        RetrievalBackend(
            extractor_backend(scene),
            backend.records,
            "test",
            backend.image_sha256,
            backend.read_image,
        )
    with pytest.raises(ValueError, match="SHA-256"):
        replace(backend, read_image=lambda image_id: b"wrong").image_bytes("candidate-0")
    with pytest.raises(ValueError, match="mixed"):
        replace(
            backend, records=(replace(backend.records[0], fit_id="stale"), *backend.records[1:])
        )
    with pytest.raises(ValueError, match="hashes"):
        replace(backend, image_sha256={})
    with pytest.raises(ValueError, match="unique"):
        replace(backend, records=(backend.records[0], backend.records[0]))


def prepared_snapshot_double(scene):
    """B-shaped published snapshot on synthetic data, never an accepted real gallery."""
    from types import SimpleNamespace

    from tree_cbir.models import FeatureExtractionResult

    source = production_shaped_backend(scene)
    fit = SimpleNamespace(
        feature_profile_id=source.profile.extractor_id,
        fit_id=source.profile.fit_id,
        fit_manifest_id="synthetic-published-batch",
        active=source.profile.active.copy(),
        clip_out_of_range=True,
    )
    observations = tuple(
        SimpleNamespace(
            image=SimpleNamespace(
                image_id=record.image_id,
                split="gallery",
                standardized_sha256=source.image_sha256[record.image_id],
            ),
            extraction=FeatureExtractionResult(
                record.normalized.copy(),
                record.valid.copy(),
                profile=source.query.extraction_profile,
            ),
            normalized=SimpleNamespace(
                values=record.normalized.copy(),
                valid=record.valid.copy(),
                fit_id=source.profile.fit_id,
            ),
        )
        for record in source.records
    )
    batch = SimpleNamespace(
        profile=source.query.extraction_profile,
        fit=fit,
        manifest_id=fit.fit_manifest_id,
        manifest_sha256="c" * 64,
        observations=observations,
    )

    def normalize(values, valid, *, fit, feature_profile_id):
        assert feature_profile_id == fit.feature_profile_id
        return SimpleNamespace(values=values.copy(), valid=valid.copy(), fit_id=fit.fit_id)

    kwargs = dict(
        registrations=source.query.registrations,
        ranking_profile=source.profile,
        normalize_features=normalize,
        read_image=source.read_image,
        expected_image_sha256=dict(source.image_sha256),
        expected_manifest_sha256="c" * 64,
    )
    return batch, kwargs


def test_prepared_gallery_adapter_wires_query_and_freezes_published_records(synthetic_tree_factory):
    from tree_cbir.services.retrieval import backend_from_prepared_gallery

    batch, kwargs = prepared_snapshot_double(synthetic_tree_factory())
    backend = backend_from_prepared_gallery(batch, **kwargs)
    assert len(backend.records) == 6 and backend.gallery_id.startswith(batch.manifest_id + ":")
    _, _, result = retrieve(
        fixture_png(25), extract=backend.query, gallery=backend.records, profile=backend.profile
    )
    assert result.status == "ok" and result.matches[0].image_id == "candidate-5"
    batch.observations[0].normalized.values[:] = 0.9
    assert backend.records[0].normalized[4] == 0
    kwargs["expected_image_sha256"].clear()
    assert len(backend.image_sha256) == 6
    assert backend.image_bytes("candidate-0") == kwargs["read_image"]("candidate-0")


def test_prepared_gallery_identity_changes_with_the_normalization_fit(synthetic_tree_factory):
    from dataclasses import replace

    from tree_cbir.services.retrieval import backend_from_prepared_gallery

    scene = synthetic_tree_factory()
    first, options = prepared_snapshot_double(scene)
    before = backend_from_prepared_gallery(first, **options)
    second, options = prepared_snapshot_double(scene)
    second.fit.fit_id = "different-synthetic-fit"
    options["ranking_profile"] = replace(options["ranking_profile"], fit_id=second.fit.fit_id)
    for observation in second.observations:
        observation.normalized.fit_id = second.fit.fit_id
    after = backend_from_prepared_gallery(second, **options)
    assert before.gallery_id != after.gallery_id
    assert before.image_sha256 == after.image_sha256


@pytest.mark.parametrize(
    "fault,message",
    [
        ("fixture", "production"),
        ("manifest", "manifest"),
        ("fit_manifest", "another"),
        ("incomplete", "incomplete"),
        ("duplicate", "unique"),
        ("image", "image"),
        ("normalization", "normalized values"),
        ("invented_validity", "invented"),
        ("registrations", "cover"),
        ("empty_registry", "cover"),
        ("query_split", "gallery-only"),
    ],
)
def test_prepared_gallery_adapter_rejects_incompatible_or_incomplete_publication(
    synthetic_tree_factory, fault, message
):
    from dataclasses import replace

    from tree_cbir.models import ExtractionProfileKind
    from tree_cbir.services.retrieval import backend_from_prepared_gallery

    batch, kwargs = prepared_snapshot_double(synthetic_tree_factory())
    if fault == "fixture":
        batch.profile = replace(batch.profile, kind=ExtractionProfileKind.FIXTURE)
    elif fault == "manifest":
        kwargs["expected_manifest_sha256"] = "d" * 64
    elif fault == "fit_manifest":
        batch.fit.fit_manifest_id = "another-manifest"
    elif fault == "incomplete":
        batch.observations = batch.observations[:-1]
    elif fault == "duplicate":
        batch.observations = (batch.observations[0], *batch.observations)
    elif fault == "image":
        kwargs["expected_image_sha256"]["candidate-0"] = "e" * 64
    elif fault == "normalization":
        batch.observations[0].normalized.values[4] = 0.9
    elif fault == "invented_validity":
        batch.observations[0].normalized.valid[0] = True
    elif fault == "registrations":
        kwargs["registrations"] = kwargs["registrations"][:-1]
    elif fault == "empty_registry":
        batch.profile = replace(batch.profile, component_versions={})
        kwargs["registrations"] = ()
    elif fault == "query_split":
        batch.observations[0].image.split = "query"
    with pytest.raises(ValueError, match=message):
        backend_from_prepared_gallery(batch, **kwargs)


def test_backend_loader_is_explicit_and_hides_factory_exception_text(
    monkeypatch, synthetic_tree_factory
):
    import sys
    from types import ModuleType

    from tree_cbir.services.retrieval import load_backend

    monkeypatch.delenv("TREE_CBIR_BACKEND", raising=False)
    assert load_backend() is None
    module = ModuleType("test_c_backend_factory")
    expected = production_shaped_backend(synthetic_tree_factory())
    module.create = lambda: expected
    monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setenv("TREE_CBIR_BACKEND", f"{module.__name__}:create")
    assert load_backend() is expected
    with pytest.raises(ValueError, match="module:factory"):
        load_backend("bad-setting")

    def broken():
        raise RuntimeError("private-connection-credential")

    module.create = broken
    with pytest.raises(RuntimeError) as error:
        load_backend()
    assert "private-connection-credential" not in str(error.value)


def frozen_protocol_fixture(directory, backend):
    """Production-shaped metadata for unit tests, never actual owner acceptance."""
    import csv
    from io import StringIO

    from test_root_evaluation import artifact

    from tree_cbir.similarity import ranking_profile_data

    gallery = [
        {
            "image_id": record.image_id,
            "image": artifact(directory, f"gallery-{i}.png", backend.image_bytes(record.image_id)),
            "group_id": f"tree-{i}",
        }
        for i, record in enumerate(backend.records)
    ]
    query_image = artifact(directory, "query.png", fixture_png(25))
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=["output_sha256"])
    writer.writeheader()
    writer.writerows({"output_sha256": item["image"]["sha256"]} for item in gallery)
    writer.writerow({"output_sha256": query_image["sha256"]})
    return {
        "schema": "task-c-retrieval-v1",
        "status": "frozen",
        "mode": "real",
        "split": "development",
        "protocol_id": "synthetic-unit-test-not-real-evidence",
        "approval_ref": "test-double-not-owner-approval",
        "dataset_manifest": artifact(directory, "fixture-manifest.csv", stream.getvalue().encode()),
        "relevance_rubric": "unit-test relevance only",
        "gallery_id": backend.gallery_id,
        "ranking": ranking_profile_data(backend.profile),
        "gallery": gallery,
        "queries": [
            {
                "query_id": "unseen-test-query",
                "image": query_image,
                "group_id": "unseen-tree",
                "judgment_scope": "complete",
                "judgments": {
                    record.image_id: record.image_id == "candidate-5" for record in backend.records
                },
                "assessors": ["independent-fixture-author"],
                "assessment_date": "2026-12-03",
            }
        ],
    }


def test_frozen_protocol_runs_with_matching_read_snapshot_and_no_label_inference(
    tmp_path, synthetic_tree_factory
):
    import json
    from dataclasses import replace

    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    backend = production_shaped_backend(synthetic_tree_factory())
    protocol = frozen_protocol_fixture(tmp_path, backend)
    path = tmp_path / "frozen.json"
    path.write_text(json.dumps(protocol), encoding="utf-8")
    report = api["evaluate_frozen_protocol"](path, backend)
    assert report["completed"] == 1 and report["hash_separation_verified"]
    assert report["all_group_identities_known"] and report["quality_gate"] == "NOT_ASSESSED"
    assert report["results"][0]["ids"][0] == "candidate-5"
    with pytest.raises(ValueError, match="configuration"):
        api["evaluate_frozen_protocol"](path, replace(backend, gallery_id="stale-gallery"))


def test_protocol_rejects_group_leakage_bad_judgments_and_unknown_approvals(
    tmp_path, synthetic_tree_factory
):
    import copy
    import json

    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    backend = production_shaped_backend(synthetic_tree_factory())
    original = frozen_protocol_fixture(tmp_path, backend)
    path = tmp_path / "protocol.json"
    for change, message in [
        (lambda p: p["queries"][0].update(group_id="tree-0"), "group leakage"),
        (lambda p: p["queries"][0]["judgments"].update({"candidate-0": 1}), "booleans"),
        (lambda p: p["queries"][0]["judgments"].pop("candidate-0"), "whole frozen gallery"),
        (lambda p: p.update(approval_ref=None), "approval"),
    ]:
        protocol = copy.deepcopy(original)
        change(protocol)
        path.write_text(json.dumps(protocol), encoding="utf-8")
        with pytest.raises(ValueError, match=message):
            api["load_retrieval_protocol"](path)
    original["queries"][0].update(judgment_scope="partial", judgments={"candidate-5": True})
    path.write_text(json.dumps(original), encoding="utf-8")
    case = api["load_retrieval_protocol"](path)["cases"][0]
    assert case.relevant_total is None and case.judged == {"candidate-5"}


def test_protocol_templates_are_drafts_and_never_overwrite_frozen_files(tmp_path):
    import json

    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))
    result = api["write_protocol_templates"](tmp_path)
    assert result["status"] == "DRAFT" and len(result["created"]) == 3
    path = tmp_path / "retrieval_protocol.json"
    original = path.read_bytes()
    assert json.loads(original)["approval_ref"] is None
    with pytest.raises(ValueError, match="draft"):
        api["load_retrieval_protocol"](path)
    with pytest.raises(FileExistsError):
        api["write_protocol_templates"](tmp_path)
    assert path.read_bytes() == original


def test_query_raw_trace_survives_normalizer_mutation(synthetic_tree_factory):
    from dataclasses import replace

    import numpy as np

    from tree_cbir.similarity import Record

    scene = synthetic_tree_factory()
    backend = extractor_backend(scene)

    def mutating_normalizer(result):
        result.values[:] = 0
        return Record(
            "query",
            np.zeros(38),
            result.valid.copy(),
            backend.extraction_profile.identity,
            backend.ranking_profile.fit_id,
        )

    evidence = replace(backend, normalize=mutating_normalizer)(scene.rgb)
    assert evidence.raw[4] == evidence.raw[9] == 0.5


def test_evaluation_records_normalization_io_failure_without_secret_text(gallery):
    api = run_path(str(Path(__file__).resolve().parents[2] / "scripts/evaluate.py"))

    def broken(rgb):
        raise OSError("private-connection-details")

    report = api["evaluate_queries"](
        [api["EvaluationCase"]("query", fixture_png(25), frozenset({"tree-22"}))],
        extract=broken,
        gallery=gallery.records,
        profile=gallery.profile,
    )
    assert report["failures"] == 1 and report["precision_at_5"] == {"mean": 0, "count": 1}
    assert report["results"][0]["error_type"] == "OSError"
    assert "private-connection-details" not in str(report)


def test_b_frozen_gallery_fit_to_c_exact_ranking(tmp_path):
    """Exercise the published B API when available; never fit on real query data."""
    import numpy as np

    from tree_cbir.models import ExtractionProfile, ExtractionProfileKind, FeatureExtractionResult
    from tree_cbir.services.retrieval import FrozenFitNormalizer
    from tree_cbir.similarity import RankingProfile, rank

    normalization = pytest.importorskip("tree_cbir.normalization")
    if not hasattr(normalization, "fit_minmax"):
        pytest.skip(
            "requires TASK-B's published Min-Max implementation; integration remains blocked"
        )
    from tree_cbir.services.dataset import DatasetImage, prepare_gallery_batch

    extraction_profile = ExtractionProfile(
        "synthetic-b-c-integration", "1", ExtractionProfileKind.FIXTURE, {}
    )
    images = tuple(
        DatasetImage(
            f"synthetic-{index}",
            Path(tmp_path) / f"unopened-fixture-{index}.png",
            "1" * 64,
            "2" * 64,
        )
        for index in range(6)
    )

    def observation(index):
        values, valid = np.zeros(38), np.zeros(38, dtype=bool)
        values[[0, 4, 9]], valid[[0, 4, 9]] = [17, index, index], True
        return FeatureExtractionResult(values, valid, profile=extraction_profile)

    gallery = prepare_gallery_batch(
        images,
        manifest_id="synthetic-b-c-fit-only",
        profile=extraction_profile,
        extract=lambda image: observation(int(image.image_id.rsplit("-", 1)[1])),
    )
    fit_id = gallery.fit.fit_id
    bounds = gallery.fit.minimum.copy(), gallery.fit.maximum.copy()
    profile = RankingProfile(
        "synthetic-b-c-ranking",
        extraction_profile.identity,
        fit_id,
        gallery.fit.active.copy(),
        (0.5, 0.5, 0, 0, 0),
        1,
        1,
    )
    adapter = FrozenFitNormalizer(gallery.fit, profile, normalization.normalize_features)
    records = tuple(
        adapter.record(item.image.image_id, item.normalized) for item in gallery.observations
    )
    query = observation(2.5)
    query.values[37], query.valid[37] = 999, True  # No gallery support: never becomes valid.
    normalized_query = adapter(query)
    result = rank(normalized_query, records, profile)
    # Independent exhaustive oracle for these two equally weighted varying dimensions.
    oracle = sorted(
        ((1 - abs(2.5 - i) / 5, f"synthetic-{i}") for i in range(6)),
        key=lambda pair: (-pair[0], pair[1]),
    )[:5]
    assert result.status == "ok" and result.eligible_count == 6
    assert [item.image_id for item in result.matches] == [pair[1] for pair in oracle]
    assert [item.score for item in result.matches] == pytest.approx([pair[0] for pair in oracle])
    assert gallery.observations[0].normalized.valid[0]  # B's supported constant is retained.
    assert not normalized_query.valid[0] and not normalized_query.valid[37]
    assert all(not record.valid[0] for record in records)
    query.values[[4, 9]] = 100
    clipped = adapter(query)
    np.testing.assert_array_equal(clipped.normalized[[4, 9]], [1, 1])
    assert gallery.fit.fit_id == fit_id  # Query application never refits the gallery.
    np.testing.assert_array_equal(gallery.fit.minimum, bounds[0])
    np.testing.assert_array_equal(gallery.fit.maximum, bounds[1])


def test_actual_b_prepared_publication_to_a_query_and_c_backend(tmp_path, synthetic_tree_factory):
    from hashlib import sha256

    import numpy as np

    from tree_cbir.models import FeatureExtractionResult
    from tree_cbir.services.retrieval import backend_from_prepared_gallery
    from tree_cbir.similarity import RankingProfile, rank

    normalization = pytest.importorskip("tree_cbir.normalization")
    if not hasattr(normalization, "fit_minmax"):
        pytest.skip("requires B's prepared-gallery and frozen-fit implementation")
    from tree_cbir.services.dataset import DatasetImage, prepare_gallery_batch

    # Production-shaped test doubles only; no accepted M2/M3 or actual images are asserted.
    supplied = production_shaped_backend(synthetic_tree_factory())
    images = tuple(
        DatasetImage(
            record.image_id,
            tmp_path / f"synthetic-unopened-{index}.png",
            "1" * 64,
            sha256(supplied.image_bytes(record.image_id)).hexdigest(),
        )
        for index, record in enumerate(supplied.records)
    )

    def extract(image):
        values, valid = np.zeros(38), np.zeros(38, dtype=bool)
        values[[0, 4, 9]] = [
            17,
            int(image.image_id.rsplit("-", 1)[1]),
            int(image.image_id.rsplit("-", 1)[1]),
        ]
        valid[[0, 4, 9]] = True
        return FeatureExtractionResult(values, valid, profile=supplied.query.extraction_profile)

    batch = prepare_gallery_batch(
        images,
        manifest_id="synthetic-published-actual-b",
        profile=supplied.query.extraction_profile,
        extract=extract,
    )
    fit_id = batch.fit.fit_id
    ranking = RankingProfile(
        "synthetic-published-ranking",
        batch.profile.identity,
        fit_id,
        batch.fit.active.copy(),
        (0.5, 0.5, 0, 0, 0),
        1,
        1,
    )
    backend = backend_from_prepared_gallery(
        batch,
        registrations=supplied.query.registrations,
        ranking_profile=ranking,
        normalize_features=normalization.normalize_features,
        read_image=supplied.read_image,
        expected_image_sha256={image.image_id: image.standardized_sha256 for image in images},
        expected_manifest_sha256=batch.manifest_sha256,
    )
    evidence = backend.query(synthetic_tree_factory().rgb)
    result = rank(evidence.record, backend.records, backend.profile)
    oracle = sorted(
        ((1 - abs(0.5 - i) / 5, f"candidate-{i}") for i in range(6)),
        key=lambda pair: (-pair[0], pair[1]),
    )[:5]
    assert [item.image_id for item in result.matches] == [pair[1] for pair in oracle]
    assert [item.score for item in result.matches] == pytest.approx([pair[0] for pair in oracle])
    assert all(not record.valid[0] for record in backend.records)
    assert batch.observations[0].normalized.valid[0]  # B's supported-constant flag is preserved.
    assert batch.fit.fit_id == fit_id and len(backend.records) == 6
