"""Capture genuine PostgreSQL query and Streamlit evidence for the redesign."""

import argparse
import json
import os
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from streamlit.testing.v1 import AppTest

from tree_cbir.services.structure_retrieval import load_structure_gallery


def independent_exact(trace, observations):
    query = trace["query_at_database_precision"]
    scores = []
    for observation in observations:
        if not observation.usable:
            continue
        candidate = observation.descriptor.tolist()
        cell_costs = []
        for offset in range(0, len(query), 9):
            orientation = sum(abs(query[j] - candidate[j]) for j in range(offset, offset + 8)) / 2
            energy = abs(query[offset + 8] - candidate[offset + 8])
            cell_costs.append(0.8 * orientation + 0.2 * energy)
        scores.append((sum(cell_costs) / len(cell_costs), observation.image.image_id))
    best = sorted(scores)[:5]
    assert [name for _, name in best] == [m["image_id"] for m in trace["matches"]]
    np.testing.assert_allclose(
        [d for d, _ in best], [m["distance"] for m in trace["matches"]], atol=1e-14
    )


def save_sheet(folder, trace):
    names = ["standardized.png", *[m["image_id"] for m in trace["matches"]]]
    sheet = Image.new("RGB", (190 * len(names), 285), "white")
    draw = ImageDraw.Draw(sheet)
    for i, name in enumerate(names):
        with Image.open(folder / name) as image:
            image.thumbnail((185, 250))
            sheet.paste(image, (i * 190, 0))
        label = "Query" if i == 0 else f"{i}. {name}  {trace['matches'][i - 1]['score']:.4f}"
        draw.text((i * 190 + 4, 255), label, fill="black")
    sheet.save(folder / "ranked-contact.jpg", quality=90)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("gallery")
    p.add_argument("out", type=Path)
    p.add_argument("queries", nargs="+", type=Path)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    gallery = load_structure_gallery(os.environ["DATABASE_URL"], args.gallery)
    os.environ["TREE_CBIR_STRUCTURE_GALLERY"] = args.gallery
    blank = BytesIO()
    Image.new("RGB", (768, 1024), "#909090").save(blank, format="PNG")
    sources = [(q.stem, q.name, q.read_bytes()) for q in args.queries]
    sources.append(("fixture-flat", "query.png", blank.getvalue()))
    for name, filename, raw in sources:
        folder = args.out / name
        folder.mkdir()
        (folder / filename).write_bytes(raw)
        rgb, trace = gallery.search(raw)
        if trace["status"] == "ok":
            independent_exact(trace, gallery.observations)
        elif name == "fixture-flat":
            assert trace["status"] == "insufficient_structure" and not trace["matches"]
        Image.fromarray(rgb).save(folder / "standardized.png")
        for match in trace["matches"]:
            (folder / match["image_id"]).write_bytes(gallery.image_bytes(match["image_id"]))
        save_sheet(folder, trace)
        page = AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40
        )
        page.run()
        page.file_uploader[0].upload(
            filename, raw, "image/png" if filename.endswith(".png") else "image/jpeg"
        )
        page.run()
        page.button[0].click().run()
        assert not page.exception and not page.error, list(page.exception) + list(page.error)
        _, ui_trace = page.session_state["structure_result"]
        assert ui_trace["matches"] == trace["matches"] and ui_trace["status"] == trace["status"]
        trace["streamlit_warnings"] = [item.value for item in page.warning]
        (folder / "trace.json").write_text(json.dumps(trace, indent=2), encoding="utf-8")
        print(f"{filename}: {trace['status']}; {len(trace['matches'])} returned.")


if __name__ == "__main__":
    main()
