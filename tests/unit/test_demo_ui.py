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
    page.file_uploader[0].set_value(("broken.png", b"bad", "image/png"))
    page.button[0].click().run()
    assert page.error and not page.dataframe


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
