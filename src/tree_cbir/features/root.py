"""X20–X25 from a root observation, optional trunk geometry and full-image edges."""

from dataclasses import asdict, dataclass
from math import hypot, isfinite, sqrt

import networkx as nx
import numpy as np
from scipy.ndimage import binary_erosion
from scipy.spatial import cKDTree

from ..component_contracts import (
    ComponentResult,
    ComponentSegmentation,
    MeasurementQuality,
    RootGeometry,
    TrunkGeometry,
    validate_mask,
)
from ..config import FEATURE_GROUP_SLICES, FEATURE_IDS, FeatureGroup
from ..models import BinaryMask, SegmentationStatus

_IDS = FEATURE_IDS[FEATURE_GROUP_SLICES[FeatureGroup.ROOT]]
_MEASURED = MeasurementQuality.MEASURED


@dataclass(frozen=True)
class RootMeasurementConfig:
    """Explicit A14 experimental anchor radius (in trunk widths) and exterior length (px)."""

    anchor_widths: float
    min_departure_px: float

    def __post_init__(self):
        if not isfinite(self.anchor_widths) or self.anchor_widths <= 0:
            raise ValueError("anchor_widths must be positive and finite")
        if not isfinite(self.min_departure_px) or self.min_departure_px < 0:
            raise ValueError("min_departure_px must be nonnegative and finite")


def _skeleton_graph(mask):
    nodes = set(zip(*np.nonzero(mask), strict=True))
    graph = nx.Graph()
    graph.add_nodes_from(nodes)
    for y, x in nodes:
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            other = (y + dy, x + dx)
            if other not in nodes:
                continue
            if dy and dx and ((y + dy, x) in nodes or (y, x + dx) in nodes):
                continue
            graph.add_edge((y, x), other, weight=sqrt(2) if dy and dx else 1)
    return graph


def _thickness(mask, samples):
    # For an integer pixel center, the nearest point on a unit cell face is
    # its midpoint or an endpoint. Include all three for each exposed face.
    y, x = np.nonzero(mask)
    padded = np.pad(mask, 1)
    faces = []
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        boundary = ~padded[y + 1 + dy, x + 1 + dx]
        centers = np.column_stack((y[boundary] + dy / 2, x[boundary] + dx / 2))
        tangent = np.array([dx, dy]) / 2
        faces.extend((centers, centers + tangent, centers - tangent))
    distances, _ = cKDTree(np.concatenate(faces)).query(samples)
    return float(2 * np.median(distances))


def measure_root_features(
    observation: ComponentSegmentation[RootGeometry],
    trunk: ComponentSegmentation[TrunkGeometry] | None,
    edges: BinaryMask,
    config: RootMeasurementConfig,
) -> ComponentResult[RootGeometry]:
    """Measure a known mask. Supply a configured edge map computed before masking."""
    if observation.group != FeatureGroup.ROOT or (trunk and trunk.group != FeatureGroup.TRUNK):
        raise ValueError("expected root observation and optional trunk observation")
    validate_mask(edges)
    values = np.zeros(6)
    valid = np.zeros(6, dtype=bool)
    reasons = dict.fromkeys(_IDS, "root_observation_unreliable")
    details = {"measurement_profile": "root-math-v1", "config": asdict(config)}

    def record(index, value):
        values[index] = value
        valid[index] = True
        del reasons[_IDS[index]]

    def result():
        return ComponentResult(
            observation, _IDS, values, valid, {**details, "invalid_features": reasons}
        )

    state = observation.state.status
    if state not in (SegmentationStatus.RELIABLE, SegmentationStatus.CONFIRMED_ABSENT):
        return result()

    root = observation.result.masks["root"]
    roi = observation.result.masks.get("root_roi")
    geom = observation.geometry
    stem = (
        trunk.geometry
        if trunk and trunk.state.status in (SegmentationStatus.RELIABLE, SegmentationStatus.PARTIAL)
        else None
    )
    width = stem.width.value if stem and stem.width.quality == _MEASURED else None
    base = stem.base.value if stem and stem.base.quality == _MEASURED else None
    roi_area = int(roi.sum()) if roi is not None else 0
    area = int(root.sum())
    details.update(root_pixels=area, roi_pixels=roi_area)
    if geom and geom.roi_quality == _MEASURED and roi_area and width and base is not None:
        record(0, area / roi_area)
    else:
        reasons["X20"] = "trusted_roi_base_and_positive_width_required"
    if state == SegmentationStatus.CONFIRMED_ABSENT:
        reasons.update(dict.fromkeys(_IDS[1:], "no_exposed_root"))
        return result()

    record(5, np.count_nonzero(edges & root) / area)
    domain = np.ones_like(root) if roi is None else roi
    if np.any(root & ~binary_erosion(domain, structure=np.ones((3, 3), dtype=bool))):
        reasons.update(dict.fromkeys(_IDS[1:5], "root_extent_possibly_clipped"))
        return result()
    xs = np.nonzero(root)[1]
    record(1, (xs.max() - xs.min()) / root.shape[1])
    if not geom or geom.skeleton.quality != _MEASURED:
        reasons.update(dict.fromkeys(_IDS[2:5], "measured_skeleton_required"))
        return result()
    sk = geom.skeleton.value
    if not sk.any() or np.any(sk & ~root):
        reasons.update(dict.fromkeys(_IDS[2:5], "skeleton_empty_or_outside_root"))
        return result()
    graph = _skeleton_graph(sk)
    record(3, graph.size(weight="weight") / hypot(*root.shape))
    if base is None or not width:
        reasons["X22"] = reasons["X24"] = "trusted_base_and_positive_measured_width_required"
        return result()

    radius = config.anchor_widths * width
    anchor = {p for p in graph if hypot(p[1] - base[0], p[0] - base[1]) <= radius}
    samples = [p for p in graph if p not in anchor and graph.degree(p) < 3]
    details["thickness_sample_count"] = len(samples)
    if samples:
        record(2, _thickness(root, samples) / width)
    else:
        reasons["X22"] = "no_supported_thickness_samples"
    if not anchor:
        reasons["X24"] = "base_connection_unobserved"
        return result()
    exterior = graph.subgraph(set(graph) - anchor)
    departures = 0
    for part in nx.connected_components(exterior):
        if any(neighbor in anchor for p in part for neighbor in graph[p]):
            if exterior.subgraph(part).size(weight="weight") >= config.min_departure_px:
                departures += 1
    record(4, departures)
    return result()
