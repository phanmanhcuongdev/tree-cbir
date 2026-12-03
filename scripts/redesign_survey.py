"""Checksum, describe and sample the authorized canonical corpus without modifying it."""

import argparse
import csv
import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


def contact_sheet(rows, root, path, *, columns=6):
    width, height, gap = 160, 210, 8
    sheet = Image.new(
        "RGB",
        (columns * (width + gap), ((len(rows) + columns - 1) // columns) * height),
        "#f2f4f6",
    )
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(15)
    for i, row in enumerate(rows):
        x, y = (i % columns) * (width + gap), (i // columns) * height
        with Image.open(root / row["standardized_path"]) as image:
            thumbnail = ImageOps.contain(image, (width, height - 24))
            sheet.paste(thumbnail, (x, y))
        draw.text((x + 5, y + height - 21), row["standardized_path"], font=font, fill="#17212a")
    sheet.save(path, quality=90)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    rows = list(csv.DictReader(args.manifest.read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == len({row["output_sha256"] for row in rows}) == 507
    rng_order = sorted(
        rows, key=lambda r: sha256(("redesign-split-1:" + r["output_sha256"]).encode()).digest()
    )
    splits = {
        "survey": rng_order[:48],
        "judged_gallery": rng_order[48:108],
        "development_queries": rng_order[108:120],
        "validation_queries": rng_order[120:132],
        "assessment_queries": rng_order[132:144],
    }
    (args.output / "split.json").write_text(
        json.dumps(
            {role: [r["standardized_path"] for r in members] for role, members in splits.items()},
            indent=2,
        ),
        encoding="utf-8",
    )
    for role, members in splits.items():
        if role == "assessment_queries":
            continue
        for i in range(0, len(members), 24):
            contact_sheet(
                members[i : i + 24], args.images, args.output / f"{role}-{i // 24 + 1}.jpg"
            )
    measures = []
    for row in rows:
        name = row["standardized_path"]
        data = (args.images / name).read_bytes()
        if sha256(data).hexdigest() != row["output_sha256"]:
            raise ValueError(f"checksum mismatch for {name}")
        rgb = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR_RGB)
        if rgb is None or rgb.shape != (1024, 768, 3):
            raise ValueError(f"canonical image mismatch for {name}")
        small = cv2.resize(rgb, (96, 128), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
        hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
        center = gray[:, 24:72]
        outer = np.concatenate((gray[:, :12], gray[:, -12:]), axis=1)
        measures.append(
            {
                "image_id": name,
                "luminance_mean": float(gray.mean() / 255),
                "luminance_spread": float(gray.std() / 255),
                "saturation_mean": float(hsv[..., 1].mean() / 255),
                "edge_fraction": float((cv2.Canny(gray, 40, 100) != 0).mean()),
                "center_border_brightness_delta": float(abs(center.mean() - outer.mean()) / 255),
            }
        )
    frozen = json.loads(args.baseline.read_text(encoding="utf-8"))
    report = {
        "count": len(rows),
        "unique_output_digests": len({row["output_sha256"] for row in rows}),
        "source_dimensions": Counter(row["original_dimensions"] for row in rows),
        "transformations": Counter(row["applied_transformation"] for row in rows),
        "p10_median_p90": {
            key: np.percentile([r[key] for r in measures], [10, 50, 90]).tolist()
            for key in measures[0]
            if key != "image_id"
        },
        "baseline": {
            key: frozen[key]
            for key in (
                "extracted",
                "nonempty_validity",
                "states",
                "groups",
                "invalid_reasons_by_dimension",
                "valid_dimensions_per_image_distribution",
            )
        },
    }
    (args.output / "survey.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with (args.output / "image-statistics.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=measures[0])
        writer.writeheader()
        writer.writerows(measures)


if __name__ == "__main__":
    main()
