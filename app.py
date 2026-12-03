"""Local tree-image retrieval demonstration."""

import json
from dataclasses import asdict

import streamlit as st

from tree_cbir.config import FEATURE_IDS
from tree_cbir.services.retrieval import FixtureGallery, build_query_trace, fixture_png, retrieve

st.set_page_config(page_title="Tìm ảnh cây")
st.title("Tìm ảnh cây tương đồng")
mode = st.radio("Nguồn dữ liệu", ["Dữ liệu mẫu", "Kho ảnh thật"], horizontal=True)
if mode == "Kho ảnh thật":
    st.info("Kho ảnh thật cần bộ trích xuất M2 của A và kho ảnh M3 của B.")
    st.stop()

st.caption("Dữ liệu tổng hợp · Đo X4, X9 và 18 đặc trưng rễ, mặt đất, nền (X20–X37).")
sample = fixture_png(25)
st.download_button("Tải PNG mẫu", sample, "cay-mau.png", "image/png")
uploaded = st.file_uploader("Tải PNG cây tổng hợp hoặc chạy với cây mẫu bên dưới", type=["png"])
small = st.checkbox("Thử với kho chỉ có 3 ảnh")
if st.button("Tìm ảnh", type="primary"):

    @st.cache_resource
    def load_fixture():
        return FixtureGallery()

    gallery = load_fixture()
    try:
        rgb, evidence, result = retrieve(
            uploaded.getvalue() if uploaded else sample,
            extract=gallery.extract,
            gallery=gallery.records[:3] if small else gallery.records,
            profile=gallery.profile,
        )
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    st.image(rgb, width=180, caption="Ảnh truy vấn")
    if result.status == "insufficient_query":
        st.warning("Ảnh truy vấn chưa có đủ đặc trưng thân hoặc tán cây để so sánh.")
    elif result.status != "ok":
        st.warning(f"Chỉ có {result.eligible_count} ảnh đủ điều kiện.")
    trace = build_query_trace(evidence, result, gallery.profile)
    st.caption(f"Độ phủ đặc trưng truy vấn: {trace['query']['weighted_coverage']:.1%}")
    st.download_button(
        "Tải chi tiết phép tính (JSON)",
        json.dumps(trace, ensure_ascii=False, allow_nan=False, indent=2),
        "truy-van-mau.json",
        "application/json",
    )
    for column, match in zip(st.columns(len(result.matches) or 1), result.matches):
        column.image(gallery.images[match.image_id], caption=match.image_id)
        column.write(f"{match.score:.4f}")
    with st.expander("Mặt nạ và đặc trưng truy vấn"):
        for column, (name, mask) in zip(st.columns(len(evidence.masks)), evidence.masks.items()):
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
