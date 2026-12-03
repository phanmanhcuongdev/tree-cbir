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
