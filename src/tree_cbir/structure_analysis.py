"""Present the measurements captured by the production spatial-gradient pipeline."""

import csv
import os
from io import StringIO

import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw

from .features.crown_structure import FEATURE_NAMES


def vector_rows(vector, *, raw, usable, candidate=None):
    rows = []
    for index, name in enumerate(FEATURE_NAMES):
        cell, _ = name.split(".")
        offset = index % 9
        row = {
            "Index": index,
            "Đặc trưng": name,
            "Ô": cell,
            "Ý nghĩa": (f"Bin hướng tâm {22.5 * offset:g}°" if offset < 8 else "Năng lượng biên"),
            "Trước L1": raw[index] if offset < 8 else None,
            "Chuẩn hóa (float32)": vector[index],
            "Ảnh đạt ngưỡng": usable,
        }
        if candidate is not None:
            row["Ứng viên (PostgreSQL)"] = candidate[index]
            row["|Chênh lệch|"] = abs(vector[index] - candidate[index])
        rows.append(row)
    return rows


def as_csv(rows):
    buffer = StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")


def gradient_images(evidence):
    """True arrays, converted to display colors and enlarged by the browser."""
    magnitude = evidence["magnitude"]
    display_magnitude = (
        np.uint8(magnitude * (255 / magnitude.max()))
        if magnitude.max()
        else (np.zeros_like(magnitude, dtype=np.uint8))
    )
    hsv = np.zeros((*magnitude.shape, 3), dtype=np.uint8)
    hsv[..., 0] = np.uint8(evidence["orientation_bins"] * (255 / 8))
    hsv[..., 1] = 255
    hsv[..., 2] = np.uint8(evidence["normalized_edge"] * 255)
    grid = Image.fromarray(evidence["resized"]).resize((288, 384))
    draw = ImageDraw.Draw(grid)
    for y in range(4):
        for x in range(3):
            draw.rectangle((96 * x, 96 * y, 96 * x + 95, 96 * y + 95), outline="yellow")
            draw.text((96 * x + 4, 96 * y + 4), f"{y + 1},{x + 1}", fill="yellow", stroke_width=1)
    return {
        "Độ lớn gradient (co thang theo cực đại ảnh)": display_magnitude,
        "Hướng gradient (màu 0–180°, độ sáng theo biên đã chuẩn hóa)": Image.fromarray(
            hsv, mode="HSV"
        ).convert("RGB"),
        "Lưới 4 hàng × 3 cột (đường kẻ minh họa)": grid,
    }


def _image_stages(target, source, processed, evidence, *, reference=False):
    width, height = evidence["original_size"]
    after_height, after_width = processed.shape[:2]
    first, second = target.columns(2)
    name = "Ảnh gốc"
    if reference and not evidence.get("verified_original"):
        name = "Tệp gallery đã chuẩn hóa"
    first.image(source, caption=f"{name} · {width} × {height}", width=170)
    second.image(
        processed, caption=f"RGB sau tiền xử lý · {after_width} × {after_height}", width=170
    )
    for col, (name, image) in zip(
        target.columns(3),
        (
            ("RGB 96 × 128", evidence["resized"]),
            ("Mức xám [0,1]", evidence["grayscale"]),
            ("Gaussian 3 × 3", evidence["smoothed"]),
        ),
        strict=True,
    ):
        col.image(image, caption=name, width=120)
    maps = gradient_images(evidence)
    maps["Độ lớn đã chuẩn hóa và chặn [0,1]"] = evidence["normalized_edge"]
    for col, (name, image) in zip(target.columns(4), maps.items(), strict=True):
        col.image(image, caption=name, width=120)


def _histogram(vector, cell, candidate=None):
    start = 9 * cell
    frame = pd.DataFrame(
        {"Góc tâm (°)": np.arange(8) * 22.5, "Truy vấn": vector[start : start + 8]}
    )
    if candidate is not None:
        frame["Ứng viên"] = candidate[start : start + 8]
    st.bar_chart(frame, x="Góc tâm (°)", stack=False)
    energy = f"Năng lượng biên truy vấn {vector[start + 8]:.8f}"
    if candidate is not None:
        energy += f" · ứng viên {candidate[start + 8]:.8f}"
    st.caption(energy)


def _cell_label(index):
    return f"Hàng {index // 3 + 1}, cột {index % 3 + 1}"


def _cell_rows(match, other=None):
    rows = []
    for i, (orientation, energy, cost) in enumerate(
        zip(
            match["orientation_tv"],
            match["energy_l1"],
            match["weighted_cell_distances"],
            strict=True,
        )
    ):
        row = {
            "Ô": _cell_label(i),
            "TV hướng": orientation,
            "Sai khác năng lượng": energy,
            "Chi phí ô": cost,
            "Đóng góp vào D": cost / 12,
        }
        if other is not None:
            other_cost = other["weighted_cell_distances"][i]
            row["Chi phí ô đối chiếu"] = other_cost
            row["Đóng góp vào D(A) − D(B)"] = (cost - other_cost) / 12
        rows.append(row)
    return rows


@st.cache_data(max_entries=12, show_spinner=False)
def _reference_evidence(_gallery, snapshot, image_id):
    return _gallery.image_evidence(image_id, originals=os.getenv("TREE_CBIR_ORIGINALS"))


def render_analysis(gallery, source, processed, trace, evidence):
    st.subheader("Phân tích kỹ thuật")
    vector = trace["query_at_database_precision"]
    usable = trace["query_usable"]
    query_tab, pair_tab, order_tab = st.tabs(["Ảnh truy vấn", "So sánh ảnh", "Giải thích thứ hạng"])
    with query_tab:
        _image_stages(st, source, processed, evidence)
        st.caption(
            "Bản đồ màu và đường lưới phục vụ quan sát. Các ảnh RGB thu nhỏ, mức xám và Gaussian "
            "là đầu vào thực tế của các bước trích xuất."
        )
        st.write(
            f"Sobel 3 × 3, hệ số 1/8 · 32 × 32 px mỗi ô · hướng không dấu · "
            f"p90 độ lớn với sàn 0,006 cho thang {trace['contrast_scale']:.8f} · "
            "trọng số ngang Gaussian tâm 47,5 và σ = 33 px."
        )
        stats = trace["input_checks"]
        st.write(
            f"p95 − p05 mức xám {stats['intensity_p95_minus_p05']:.8f} (tối thiểu 0,055) · "
            f"tỷ lệ gradient > 0,018 trong cột [16,80) "
            f"{stats['central_gradient_fraction']:.8f} (tối thiểu 0,006)."
        )
        st.line_chart(pd.DataFrame({"Index": range(len(vector)), "Truy vấn": vector}), x="Index")
        query_rows = vector_rows(vector, raw=trace["raw"], usable=usable)
        st.dataframe(query_rows, hide_index=True)
        st.caption(
            "Cột trước L1 là phiếu đã tích lũy. Năng lượng biên là trung bình trọng số "
            "và đã ở trong [0,1]."
        )
        st.download_button(
            "Tải vector truy vấn (CSV)", as_csv(query_rows), "vector-108.csv", "text/csv"
        )
        cell = st.selectbox("Ô histogram", range(12), format_func=_cell_label)
        _histogram(vector, cell)
    with pair_tab:
        matches = {item["image_id"]: item for item in trace["matches"]}
        if not matches:
            st.info("Truy vấn này không có ứng viên để so sánh.")
            return
        selected = st.selectbox("Ảnh kết quả để so sánh", matches)
        candidate = matches[selected]
        left, right = st.columns(2)
        left.markdown("**Truy vấn**")
        right.markdown(f"**{selected}**")
        _image_stages(left, source, processed, evidence)
        try:
            payload = _reference_evidence(gallery, trace["gallery_manifest_sha256"], selected)
        except OSError, ValueError:
            right.error("Không tái lập được hình trung gian từ tệp gallery đã đối soát.")
        else:
            _image_stages(right, *payload, reference=True)
        match_rows = vector_rows(
            vector, raw=trace["raw"], usable=usable, candidate=candidate["descriptor"]
        )
        st.dataframe(match_rows, hide_index=True)
        st.download_button(
            "Tải vector so sánh (CSV)", as_csv(match_rows), "so-sanh-108.csv", "text/csv"
        )
        pair_cell = st.selectbox("Ô histogram đối chiếu", range(12), format_func=_cell_label)
        _histogram(vector, pair_cell, candidate["descriptor"])
        st.dataframe(_cell_rows(candidate), hide_index=True)
        st.markdown(
            r"$D=\frac{1}{12}\sum_{j=1}^{12} (0.8\,TV_j+0.2\,|\Delta e_j|)$ · "
            r"$TV_j=\frac12\sum_{k=0}^7|\Delta h_{j,k}|$ · $s=\mathrm{clip}(1-D,0,1)$"
        )
        st.write(
            f"D = {sum(candidate['weighted_cell_distances']):.10f} / 12 = "
            f"{candidate['distance']:.10f} · Điểm = {candidate['score']:.10f}"
        )
    with order_tab:
        if len(matches) < 2:
            st.info("Cần ít nhất hai ứng viên để đối chiếu thứ hạng.")
            return
        names = list(matches)
        a = st.selectbox("Ứng viên A", names)
        b = st.selectbox("Ứng viên B", [name for name in names if name != a])
        first, second = matches[a], matches[b]
        st.dataframe(_cell_rows(first, second), hide_index=True)
        delta = first["distance"] - second["distance"]
        st.write(
            f"D(A) − D(B) = {delta:+.10f} · "
            f"Hạng A {names.index(a) + 1} · Hạng B {names.index(b) + 1}"
        )
        st.caption("Khoảng cách nhỏ hơn đứng trước. Khi bằng nhau, sắp theo ID tăng dần.")
