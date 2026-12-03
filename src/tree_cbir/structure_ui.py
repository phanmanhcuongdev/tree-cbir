"""Streamlit presentation for the versioned spatial-gradient gallery."""

import json
import os
from hashlib import sha256

import psycopg
import streamlit as st

from .services.structure_retrieval import load_structure_gallery


@st.cache_resource
def _backend(gallery_id, connection_scope):
    return load_structure_gallery(os.environ["DATABASE_URL"], gallery_id)


def render_structure_app(gallery_id):
    st.set_page_config(page_title="Tìm ảnh cây tương đồng")
    st.title("Tìm ảnh cây tương đồng")
    try:
        connection_scope = sha256(os.environ["DATABASE_URL"].encode()).hexdigest()
        gallery = _backend(gallery_id, connection_scope)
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
    if st.button("Tìm ảnh", type="primary", disabled=not upload):
        try:
            st.session_state["structure_result"] = gallery.search(upload.getvalue())
        except OSError, ValueError:
            st.error("Không đọc được ảnh truy vấn.")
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
    if trace["matches"]:
        cols = st.columns(len(trace["matches"]))
        for col, match_result in zip(cols, trace["matches"], strict=True):
            image_id = match_result["image_id"]
            try:
                col.image(gallery.image_bytes(image_id), caption=image_id)
            except OSError, ValueError:
                col.error(f"Không đọc được ảnh {image_id} nguyên vẹn.")
            col.write(f"{match_result['score']:.4f}")
        with st.expander("Đặc trưng và phép tính"):
            st.markdown(
                "Điểm = 1 − trung bình chi phí của 12 ô. "
                "Mỗi ô dùng 80% sai khác hướng biên và 20% sai khác năng lượng biên."
            )
            st.dataframe(
                [
                    {
                        "Ảnh": item["image_id"],
                        "Ô": f"{i // 3 + 1},{i % 3 + 1}",
                        "Khoảng cách hướng": orientation,
                        "Khoảng cách năng lượng": energy,
                        "Chi phí ô": weight,
                    }
                    for item in trace["matches"]
                    for i, (orientation, energy, weight) in enumerate(
                        zip(
                            item["orientation_tv"],
                            item["energy_l1"],
                            item["weighted_cell_distances"],
                            strict=True,
                        )
                    )
                ],
                hide_index=True,
            )
    st.download_button(
        "Tải chi tiết phép tính (JSON)",
        json.dumps(trace, ensure_ascii=False, allow_nan=False),
        "truy-van-spatial-gradient.json",
        "application/json",
    )
