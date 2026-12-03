from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

from tree_cbir.features.crown_structure import (
    DIMENSIONS,
    cell_distances,
    extract_crown,
    extract_structure,
)
from tree_cbir.redesign_database import StructureObservation
from tree_cbir.services.dataset import DatasetImage
from tree_cbir.services.structure_retrieval import StructureGallery


def _striped():
    rows = ((np.arange(1024) // 12 % 2) * 255).astype(np.uint8)
    return np.broadcast_to(rows[:, None, None], (1024, 768, 3)).copy()


def _png(array):
    stream = BytesIO()
    Image.fromarray(array).save(stream, format="PNG")
    return stream.getvalue()


def test_gradient_is_shared_with_benchmark_and_has_expected_orientation():
    rgb = _striped()
    result = extract_structure(rgb)
    assert result.usable and result.vector.shape == (DIMENSIONS,)
    assert np.array_equal(result.vector, extract_crown(rgb).vector[:DIMENSIONS])
    cells = result.vector.reshape(12, 9)
    np.testing.assert_allclose(cells[:, :8].sum(axis=1), 1)
    assert (cells[:, 4] > 0.999).all()
    orientation, energy, distance = cell_distances(result.vector, result.vector[None, :])
    assert np.array_equal(orientation, np.zeros((1, 12)))
    assert not energy.any() and not distance.any()


def test_order_and_low_information_guard():
    rgb = _striped()
    features = extract_structure(rgb)
    gallery = StructureGallery(
        "example",
        tuple(
            StructureObservation(
                DatasetImage(name, Path(name), "a" * 64, char * 64), features.vector, True, {}
            )
            for name, char in (("b.jpg", "b"), ("a.jpg", "c"))
        ),
    )
    _, trace = gallery.search(_png(rgb))
    assert trace["status"] == "insufficient_candidates"
    assert [m["image_id"] for m in trace["matches"]] == ["a.jpg", "b.jpg"]
    assert all(m["score"] == 1 for m in trace["matches"])
    _, trace = gallery.search(_png(np.zeros_like(rgb)))
    assert trace["status"] == "insufficient_structure" and not trace["matches"]
