"""Local tree-image retrieval demonstration."""

import json
import os
from dataclasses import asdict
from hashlib import sha256

import streamlit as st

from tree_cbir.config import FEATURE_IDS
from tree_cbir.models import ExtractionProfileKind
from tree_cbir.services.retrieval import (
    FixtureGallery,
    build_query_trace,
    fixture_png,
    load_backend,
    retrieve,
)
from tree_cbir.similarity import ranking_profile_digest

if structure_gallery := os.environ.get("TREE_CBIR_STRUCTURE_GALLERY"):
    from tree_cbir.structure_ui import render_structure_app

    render_structure_app(structure_gallery)
    st.stop()

st.set_page_config(page_title="Tìm ảnh cây")
st.title("Tìm ảnh cây tương đồng")
mode = st.radio("Nguồn dữ liệu", ["Dữ liệu mẫu", "Kho ảnh thật"], horizontal=True)
real_mode = mode == "Kho ảnh thật"


@st.cache_resource
def configured_backend(spec):
    return load_backend(spec)


@st.cache_resource
def load_fixture():
    return FixtureGallery()


backend = None
if real_mode:
    try:
        backend = configured_backend(os.environ.get("TREE_CBIR_BACKEND", ""))
    except ValueError, RuntimeError:
        st.session_state.pop("last_search", None)
        st.error("Không kết nối được kho ảnh thật. Cần kiểm tra cấu hình M2/M3.")
        st.stop()
    if backend is None:
        st.session_state.pop("last_search", None)
        st.info("Kho ảnh thật cần bộ trích xuất M2 của A và kho ảnh M3 của B.")
        st.stop()
    st.caption(f"Kho ảnh: {backend.gallery_id} · {len(backend.records)} ảnh")
    if backend.query.extraction_profile.kind == ExtractionProfileKind.EXPERIMENTAL:
        st.info("Cấu hình thử nghiệm trên ảnh thật.")

sample = None
if not real_mode:
    st.caption("Dữ liệu tổng hợp · Đo X4, X9 và 18 đặc trưng rễ, mặt đất, nền (X20–X37).")
    sample = fixture_png(25)
    st.download_button("Tải PNG mẫu", sample, "cay-mau.png", "image/png")
uploaded = st.file_uploader(
    "Tải ảnh cây để tìm kiếm"
    if real_mode
    else "Tải PNG cây tổng hợp hoặc chạy với cây mẫu bên dưới",
    type=["jpg", "jpeg", "png"] if real_mode else ["png"],
)
small = st.checkbox("Thử với kho chỉ có 3 ảnh") if not real_mode else False
gallery = backend if real_mode else load_fixture()
query_source = uploaded.getvalue() if uploaded else sample
signature = (
    mode,
    sha256(query_source).hexdigest() if query_source is not None else None,
    small,
    id(gallery),
    ranking_profile_digest(gallery.profile),
)
if st.session_state.get("search_signature") != signature:
    st.session_state.pop("last_search", None)
if st.button("Tìm ảnh", type="primary"):
    st.session_state.pop("last_search", None)
    if real_mode and uploaded is None:
        st.warning("Hãy chọn ảnh truy vấn trước khi tìm kiếm.")
        st.stop()
    try:
        rgb, evidence, result = retrieve(
            query_source,
            extract=gallery.query if real_mode else gallery.extract,
            gallery=gallery.records[:3] if small else gallery.records,
            profile=gallery.profile,
        )
    except (ValueError, RuntimeError, OSError) as exc:
        st.error("Không xử lý được ảnh truy vấn hoặc kho ảnh thật." if real_mode else str(exc))
        st.stop()
    trace = build_query_trace(evidence, result, gallery.profile)
    st.session_state.search_signature = signature
    st.session_state.last_search = (rgb, evidence, result, trace)

if "last_search" in st.session_state:
    rgb, evidence, result, trace = st.session_state.last_search
    st.image(rgb, width=180, caption="Ảnh truy vấn")
    if result.status == "insufficient_query":
        st.warning("Ảnh truy vấn chưa có đủ đặc trưng thân hoặc tán cây để so sánh.")
    elif result.status != "ok":
        st.warning(f"Chỉ có {result.eligible_count} ảnh đủ điều kiện.")
    st.caption(f"Độ phủ đặc trưng truy vấn: {trace['query']['weighted_coverage']:.1%}")
    st.download_button(
        "Tải chi tiết phép tính (JSON)",
        json.dumps(trace, ensure_ascii=False, allow_nan=False, indent=2),
        "truy-van.json" if real_mode else "truy-van-mau.json",
        "application/json",
    )
    for column, match in zip(st.columns(len(result.matches) or 1), result.matches):
        try:
            source = (
                gallery.image_bytes(match.image_id) if real_mode else gallery.images[match.image_id]
            )
            column.image(source, caption=match.image_id)
        except ValueError, RuntimeError, OSError:
            column.error(f"Không tải được ảnh {match.image_id} đúng phiên bản.")
        column.write(f"{match.score:.4f}")
    with st.expander("Mặt nạ và đặc trưng truy vấn"):
        items = list(evidence.masks.items())
        for offset in range(0, len(items), 3):
            for column, (name, mask) in zip(st.columns(3), items[offset : offset + 3]):
                column.image(mask.astype("uint8") * 255, caption=name)
        st.dataframe(
            [
                {
                    "Đặc trưng": k,
                    "Giá trị": float(x) if observed else None,
                    "Chuẩn hóa": float(z) if ok else None,
                    "Đo được": bool(observed),
                    "Dùng so sánh": bool(ok),
                }
                for k, x, z, observed, ok in zip(
                    FEATURE_IDS,
                    evidence.raw,
                    evidence.record.normalized,
                    evidence.raw_valid,
                    evidence.record.valid,
                    strict=True,
                )
            ]
        )
    with st.expander("Cách tính điểm"):
        st.caption(
            "Điểm = 1 − tổng đóng góp. Đóng góp = trọng số × khoảng cách đã tính phần thiếu."
        )
        st.dataframe(
            [
                {"Ảnh": match.image_id, "Độ phủ": match.coverage, **asdict(g)}
                for match in result.matches
                for g in match.groups
            ]
        )
        st.json(trace["ranking"])
        if result.rejected:
            st.json({"Ảnh không đủ điều kiện": result.rejected})
