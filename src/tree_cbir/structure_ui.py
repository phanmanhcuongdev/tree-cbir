"""Streamlit presentation for the versioned spatial-gradient gallery."""

import json
import os
from hashlib import sha256

import psycopg
import streamlit as st

from .services.structure_retrieval import load_structure_gallery
from .structure_analysis import render_analysis


@st.cache_resource
def _backend(gallery_id, connection_scope):
    timings = {}
    return load_structure_gallery(os.environ["DATABASE_URL"], gallery_id, timings=timings), timings


def render_structure_app(gallery_id):
    st.set_page_config(page_title="Tìm ảnh cây tương đồng", layout="wide")
    st.title("Tìm ảnh cây tương đồng")
    try:
        connection_scope = sha256(os.environ["DATABASE_URL"].encode()).hexdigest()
        gallery, load_times = _backend(gallery_id, connection_scope)
    except KeyError, ValueError, psycopg.Error:
        st.error("Không tải được kho ảnh PostgreSQL tương thích.")
        return

    st.caption(f"Kho PostgreSQL {gallery_id} · {len(gallery.observations)} ảnh")
    upload = st.file_uploader("Ảnh truy vấn", type=["jpg", "jpeg", "png"])
    signature = (
        (gallery_id, gallery.manifest_digest, sha256(upload.getvalue()).hexdigest())
        if upload
        else None
    )
    if st.session_state.get("structure_signature") != signature:
        st.session_state.pop("structure_result", None)
        st.session_state.pop("structure_evidence", None)
    if st.button("Tìm ảnh", type="primary", disabled=not upload):
        st.session_state.pop("structure_result", None)
        st.session_state.pop("structure_evidence", None)
        try:
            evidence = {}
            st.session_state["structure_result"] = gallery.search(
                upload.getvalue(), evidence=evidence
            )
            st.session_state["structure_evidence"] = evidence
        except OSError, ValueError:
            st.error("Không đọc được ảnh truy vấn. Hãy chọn tệp JPEG hoặc PNG hợp lệ.")
            return
        st.session_state["structure_signature"] = signature
    if "structure_result" not in st.session_state:
        return
    rgb, trace = st.session_state["structure_result"]
    st.image(rgb, width=180, caption="Ảnh truy vấn")
    match trace["status"]:
        case "already_indexed":
            st.warning("Ảnh truy vấn đã có đúng nội dung tệp trong kho. Hãy chọn ảnh ngoài kho.")
        case "insufficient_structure":
            st.warning("Ảnh truy vấn có quá ít biến thiên sáng hoặc chi tiết biên để xếp hạng.")
        case "insufficient_candidates":
            st.warning(f"Kho hiện có {len(trace['matches'])} ảnh đủ điều kiện.")
    st.caption(
        f"Đã so sánh {trace['compared_count']}/{trace['gallery_count']} ảnh · "
        f"{trace['candidate_count']} ảnh trong kho đạt ngưỡng tín hiệu."
    )
    if trace["rejected_low_signal"]:
        with st.expander("Ảnh gallery bị loại do tín hiệu thấp"):
            st.write(", ".join(trace["rejected_low_signal"]))
    if trace["matches"]:
        st.caption("Điểm tương đồng thuộc [0,1] và là thước đo của công thức xếp hạng.")
        cols = st.columns(len(trace["matches"]))
        for rank, (col, match_result) in enumerate(zip(cols, trace["matches"], strict=True), 1):
            image_id = match_result["image_id"]
            try:
                col.image(gallery.image_bytes(image_id), caption=f"{rank}. {image_id}")
            except OSError, ValueError:
                col.error(f"Không đọc được ảnh {image_id} nguyên vẹn.")
            col.write(f"Điểm {match_result['score']:.6f} · D {match_result['distance']:.6f}")
    st.download_button(
        "Tải chi tiết phép tính (JSON)",
        json.dumps(trace, ensure_ascii=False, allow_nan=False),
        "truy-van-spatial-gradient.json",
        "application/json",
    )
    if st.toggle("Hiện phân tích kỹ thuật"):
        with st.expander("Phiên bản và thời gian pipeline"):
            st.json(trace["versions"])
            st.write(
                {
                    "ms kết nối PostgreSQL, lần nạp snapshot": 1000
                    * load_times["connection_seconds"],
                    "ms đọc và dựng snapshot": 1000 * load_times["gallery_load_seconds"],
                    "ms đọc và tiền xử lý ảnh": 1000 * trace["preprocessing_seconds"],
                    "ms trích xuất, gồm chuẩn hóa": 1000 * trace["descriptor_seconds"],
                    "ms chuẩn hóa nội bộ (đã tính trong trích xuất)": 1000
                    * trace["normalization_seconds"],
                    "ms xếp hạng và ghi trace": 1000 * trace["rank_seconds"],
                    "ms tổng pipeline phía máy chủ, trước khi render": 1000
                    * trace["response_seconds"],
                }
            )
        render_analysis(
            gallery, upload.getvalue(), rgb, trace, st.session_state["structure_evidence"]
        )
