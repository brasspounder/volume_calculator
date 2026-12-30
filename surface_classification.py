# -*- coding: utf-8 -*-
"""
Headless surface classification helpers shared identically by v1 (Tk) and v2 (Qt).

Provides:
- detect_two_surfaces_heuristic(points)
- classify_surface_pairs_and_planes(points)
- resolve_two_surface_labels(points, *, preserve_explicit=False)
"""
from typing import Optional, Sequence, Tuple
import numpy as np
from scipy.spatial import ConvexHull, cKDTree


def detect_two_surfaces_heuristic(points: Sequence) -> bool:
    """Heuristically detect surveys with two parallel/independent surfaces (e.g. slabs, foundations)."""
    if not points or len(points) < 6:
        return False
    try:
        coords = np.array([[p.x, p.y, p.h] for p in points], dtype=float)
        if not np.all(np.isfinite(coords)):
            return False
        h_vals = coords[:, 2]
        h_min, h_max = float(np.min(h_vals)), float(np.max(h_vals))
        if h_max - h_min < 0.04 - 1e-10:
            return False
        span = max(float(np.ptp(coords[:, 0])), float(np.ptp(coords[:, 1])))
        if span < 1e-4:
            return False

        r_tol = min(0.35, max(0.06, span * 0.05))
        tree = cKDTree(coords[:, :2])
        pairs = tree.query_pairs(r=r_tol)
        vert_pairs = [(i, j) for i, j in pairs if abs(coords[i, 2] - coords[j, 2]) >= 0.04 - 1e-10]

        # 1. Significant share of points forms vertical pairs (e.g. slab/foundation corners >= 4 cm)
        if len(vert_pairs) >= 3 and (len(vert_pairs) * 2 >= len(points) * 0.25):
            return True

        # 2. True bimodal height gap (>= 0.20 m without intermediate points) and plan overlap
        if h_max - h_min < 0.20:
            return False
        split_candidate = (h_min + h_max) / 2.0
        idx_top = [i for i, h in enumerate(h_vals) if h > split_candidate]
        idx_bot = [i for i, h in enumerate(h_vals) if h <= split_candidate]
        if len(idx_top) >= 3 and len(idx_bot) >= 3:
            # If one height tier is strictly enclosed by the other on the 2D convex hull,
            # this is a sloped embankment/excavation rather than two parallel surfaces.
            try:
                hull = ConvexHull(coords[:, :2])
                hull_indices = set(hull.vertices)
                top_on_hull = any(i in hull_indices for i in idx_top)
                bot_on_hull = any(i in hull_indices for i in idx_bot)
                if not (top_on_hull and bot_on_hull):
                    return False
            except Exception:
                pass

            gap = float(np.min(coords[idx_top, 2]) - np.max(coords[idx_bot, 2]))
            if gap >= 0.20:
                bbox_top = (
                    np.min(coords[idx_top, 0]), np.max(coords[idx_top, 0]),
                    np.min(coords[idx_top, 1]), np.max(coords[idx_top, 1]),
                )
                bbox_bot = (
                    np.min(coords[idx_bot, 0]), np.max(coords[idx_bot, 0]),
                    np.min(coords[idx_bot, 1]), np.max(coords[idx_bot, 1]),
                )
                dx_overlap = max(0.0, min(bbox_top[1], bbox_bot[1]) - max(bbox_top[0], bbox_bot[0]))
                dy_overlap = max(0.0, min(bbox_top[3], bbox_bot[3]) - max(bbox_top[2], bbox_bot[2]))
                area_overlap = dx_overlap * dy_overlap
                area_top = max(1e-4, (bbox_top[1] - bbox_top[0]) * (bbox_top[3] - bbox_top[2]))
                area_bot = max(1e-4, (bbox_bot[1] - bbox_bot[0]) * (bbox_bot[3] - bbox_bot[2]))
                area_union = area_top + area_bot - area_overlap
                iou = area_overlap / max(1e-4, area_union)
                area_ratio = min(area_top, area_bot) / max(area_top, area_bot)
                if iou > 0.45 and area_ratio >= 0.50:
                    return True
    except Exception:
        return False
    return False


def classify_surface_pairs_and_planes(points: Sequence) -> Optional[list]:
    """
    Classify points into 'top' and 'bottom' using local vertical pairs (cKDTree),
    voting, and least-squares plane fitting for unpaired points (handles sloping slabs).
    Returns None if insufficient vertical pairs or labeled points are found.
    """
    if not points:
        return None
    try:
        coords = np.array([[p.x, p.y, p.h] for p in points], dtype=float)
        if not np.all(np.isfinite(coords)):
            return None
        span = max(float(np.ptp(coords[:, 0])), float(np.ptp(coords[:, 1])))
        if span < 1e-4:
            return None

        r_tol = min(0.35, max(0.06, span * 0.05))
        tree = cKDTree(coords[:, :2])
        pairs = tree.query_pairs(r=r_tol)
        vert_pairs = [(i, j) for i, j in pairs if abs(coords[i, 2] - coords[j, 2]) >= 0.04 - 1e-10]
        if len(vert_pairs) < 3 or (len(vert_pairs) * 2 < len(points) * 0.25):
            return None

        votes = np.zeros(len(points), dtype=int)
        for i, j in vert_pairs:
            if coords[i, 2] > coords[j, 2]:
                votes[i] += 1
                votes[j] -= 1
            elif coords[j, 2] > coords[i, 2]:
                votes[j] += 1
                votes[i] -= 1

        labels = [None] * len(points)
        for idx in range(len(points)):
            if votes[idx] > 0:
                labels[idx] = "top"
            elif votes[idx] < 0:
                labels[idx] = "bottom"

        top_idx = [i for i, lbl in enumerate(labels) if lbl == "top"]
        bot_idx = [i for i, lbl in enumerate(labels) if lbl == "bottom"]
        if len(top_idx) < 3 or len(bot_idx) < 3:
            return None

        if any(lbl is None for lbl in labels):
            x0, y0 = float(np.mean(coords[:, 0])), float(np.mean(coords[:, 1]))

            def _fit_plane(idxs):
                pts_sub = coords[idxs]
                A = np.column_stack((pts_sub[:, 0] - x0, pts_sub[:, 1] - y0, np.ones(len(idxs))))
                if np.linalg.matrix_rank(A, tol=1e-9) < 3:
                    return None
                coef, _, rank, _ = np.linalg.lstsq(A, pts_sub[:, 2], rcond=None)
                return coef if rank == 3 and np.all(np.isfinite(coef)) else None

            plane_top = _fit_plane(top_idx)
            plane_bot = _fit_plane(bot_idx)
            labeled_idx = top_idx + bot_idx
            labeled_tree = cKDTree(coords[labeled_idx, :2])
            for idx in range(len(points)):
                if labels[idx] is None:
                    dx = coords[idx, 0] - x0
                    dy = coords[idx, 1] - y0
                    z_val = coords[idx, 2]
                    if plane_top is not None and plane_bot is not None:
                        zt = plane_top[0] * dx + plane_top[1] * dy + plane_top[2]
                        zb = plane_bot[0] * dx + plane_bot[1] * dy + plane_bot[2]
                        labels[idx] = "top" if abs(z_val - zt) <= abs(z_val - zb) else "bottom"
                    else:
                        _, nn = labeled_tree.query(coords[idx, :2])
                        ref_idx = labeled_idx[int(nn)]
                        if z_val > coords[ref_idx, 2]:
                            labels[idx] = "top"
                        elif z_val < coords[ref_idx, 2]:
                            labels[idx] = "bottom"
                        else:
                            labels[idx] = labels[ref_idx]

        return labels
    except Exception:
        return None


def resolve_two_surface_labels(
    points: Sequence,
    *,
    preserve_explicit: bool = False,
) -> Tuple[Optional[list], bool]:
    """
    Resolve 'top'/'bottom' labels for a two-surface survey.

    Returns (labels, preserved_explicit):
    - If vertical-pair/plane classification succeeds -> (labels, False).
    - Else if preserve_explicit is True and points already have >=3 'top' and >=3 'bottom' -> (None, True).
    - Else falls back to midpoint height split -> (labels, False).
    """
    if not points:
        return [], False

    labels = classify_surface_pairs_and_planes(points)
    if labels is not None:
        return labels, False

    if preserve_explicit:
        n_top_exp = sum(1 for p in points if getattr(p, "surface_type", None) == "top")
        n_bot_exp = sum(1 for p in points if getattr(p, "surface_type", None) == "bottom")
        if n_top_exp >= 3 and n_bot_exp >= 3:
            return None, True

    h_vals = [p.h for p in points]
    split_candidate = (min(h_vals) + max(h_vals)) / 2.0
    return ["top" if p.h > split_candidate else "bottom" for p in points], False
