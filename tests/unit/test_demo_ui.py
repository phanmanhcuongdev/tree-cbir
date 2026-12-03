from pathlib import Path

from streamlit.testing.v1 import AppTest

from tree_cbir.services.retrieval import fixture_png


def test_uploaded_png_changes_the_ranking_and_bad_bytes_show_error():
    page = AppTest.from_file(
        str(Path(__file__).resolve().parents[2] / "app.py"), default_timeout=30
    ).run()
    page.file_uploader[0].upload("query.png", fixture_png(46), "image/png")
    page.button[0].click().run()
    assert not page.exception
    trace = page.dataframe[1].value
    assert trace.iloc[0]["Ảnh"] == "tree-46"
    assert trace["Ảnh"].nunique() == 5
    page.run()  # Download/widget reruns keep a completed query visible.
    assert not page.exception and page.dataframe[1].value.iloc[0]["Ảnh"] == "tree-46"
    page.file_uploader[0].upload("different.png", fixture_png(28), "image/png").run()
    assert not page.exception and not page.dataframe  # A new query never shows stale matches.
    page.button[0].click().run()
    assert page.dataframe[1].value.iloc[0]["Ảnh"] == "tree-28"
    page.file_uploader[0].set_value(("broken.png", b"bad", "image/png"))
    page.button[0].click().run()
    assert page.error and not page.dataframe
    page.run()
    assert not page.exception and not page.dataframe  # Errors do not resurrect old results.


def test_modes_and_degraded_run():
    page = AppTest.from_file(
        str(Path(__file__).resolve().parents[2] / "app.py"), default_timeout=30
    ).run()
    page.checkbox[0].check()
    page.button[0].click().run()
    assert not page.exception and "3" in page.warning[0].value
    assert len(page.dataframe) == 2
    page.radio[0].set_value("Kho ảnh thật").run()
    assert not page.exception and "M2" in page.info[0].value


def test_real_ui_can_consume_an_injected_backend_without_fixture_fallback(
    monkeypatch, synthetic_tree_factory
):
    from test_retrieval import production_shaped_backend

    from tree_cbir.services import retrieval

    backend = production_shaped_backend(synthetic_tree_factory())
    monkeypatch.setenv("TREE_CBIR_BACKEND", "ui_test_backend:create")
    monkeypatch.setattr(retrieval, "load_backend", lambda spec: backend)
    page = AppTest.from_file(
        str(Path(__file__).resolve().parents[2] / "app.py"), default_timeout=30
    ).run()
    page.radio[0].set_value("Kho ảnh thật").run()
    assert not page.exception and len(page.checkbox) == 0
    page.button[0].click().run()
    assert page.warning and "chọn ảnh" in page.warning[0].value
    page.file_uploader[0].upload("query.png", fixture_png(25), "image/png")
    page.button[0].click().run()
    assert not page.exception and not page.error
    assert page.dataframe[1].value["Ảnh"].nunique() == 5
    assert page.dataframe[1].value.iloc[0]["Ảnh"] == "candidate-5"
    page.run()
    assert not page.exception and page.dataframe[1].value["Ảnh"].nunique() == 5
