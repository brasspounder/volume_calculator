# -*- coding: utf-8 -*-
"""
Headless calculation input validation, array preparation, and shifted-edge
extrapolation policy shared identically by v1 (Tk) and v2 (Qt).
"""
import math
from typing import Callable, Optional, Sequence, Tuple
import numpy as np


def parse_grid_resolution(raw_value) -> Tuple[Optional[float], Optional[str]]:
    """Parse grid resolution string into a finite positive float (default 0.2 on non-numeric)."""
    try:
        res_raw = str(raw_value).replace(",", ".").strip()
        res_val = float(res_raw)
    except Exception:
        res_val = 0.2
    if not math.isfinite(res_val) or res_val <= 0:
        return None, "Шаг сетки должен быть конечным положительным числом."
    return res_val, None


def prepare_calculation_inputs(
    points: Sequence,
    boundary_indices: Sequence,
    *,
    is_two_surfaces: bool,
    work_type: str,
    inside_mask=None,
    point_surface_fn: Optional[Callable] = None,
) -> Tuple[Optional[dict], Optional[str]]:
    """
    Validate boundary indices and split points into top/bottom arrays for VolumeCalculator.

    Returns (prepared_dict, None) on success, or (None, error_message) on validation failure.
    """
    n_pts = len(points)
    raw_bounds = list(boundary_indices or [])
    if raw_bounds:
        seen_bounds = set()
        for idx_pos, bi in enumerate(raw_bounds):
            if isinstance(bi, bool) or not isinstance(bi, int):
                return None, f"Некорректный индекс точки контура: {bi!r}"
            if not (0 <= bi < n_pts):
                return None, f"Индекс точки контура вне диапазона: {bi}"
            is_closing = (idx_pos == len(raw_bounds) - 1 and len(raw_bounds) >= 4 and bi == raw_bounds[0])
            if not is_closing and bi in seen_bounds:
                return None, f"Дублирующийся индекс точки контура: {bi}"
            seen_bounds.add(bi)
            bp = points[bi]
            if not (math.isfinite(float(bp.x)) and math.isfinite(float(bp.y)) and math.isfinite(float(bp.h))):
                return None, f"Точка контура #{bi + 1} содержит неконечные координаты (NaN/Inf)."

    if 0 < len(raw_bounds) < 3:
        return None, "Контур не завершён. Выберите минимум три вершины или сбросьте контур."

    if len(raw_bounds) >= 3:
        bound_pts = np.array(
            [[points[i].x, points[i].y, points[i].h] for i in raw_bounds],
            dtype=float,
        )
    else:
        bound_pts = None

    top_list, bot_list = [], []
    bound_set = set(raw_bounds)
    for i, p in enumerate(points):
        if is_two_surfaces:
            surf = p.surface_type
            if surf == "auto":
                surf = point_surface_fn(p) if point_surface_fn is not None else None
                if surf not in ("top", "bottom"):
                    return None, f"Не определена поверхность точки #{i + 1}."
            if surf == "top":
                top_list.append([p.x, p.y, p.h])
            elif surf == "bottom":
                bot_list.append([p.x, p.y, p.h])
            continue

        if i in bound_set or p.surface_type == "boundary":
            continue

        if inside_mask is not None and not (bool(inside_mask[i]) if i < len(inside_mask) else False):
            continue

        surf = point_surface_fn(p) if point_surface_fn is not None else p.surface_type
        if surf == "top":
            top_list.append([p.x, p.y, p.h])
        elif surf == "bottom":
            bot_list.append([p.x, p.y, p.h])

    top_arr = np.array(top_list, dtype=float) if top_list else np.empty((0, 3), dtype=float)
    bot_arr = np.array(bot_list, dtype=float) if bot_list else np.empty((0, 3), dtype=float)

    if is_two_surfaces:
        for label, arr in (("Верх (top)", top_arr), ("Низ (bottom)", bot_arr)):
            if len(arr) < 3:
                return None, (
                    f"Для расчёта по двум независимым поверхностям недостаточно точек в поверхности '{label}' (минимум 3)."
                )
            if not np.all(np.isfinite(arr)):
                return None, f"Поверхность '{label}' содержит неконечные координаты (NaN/Inf)."
            xy_local = arr[:, :2] - arr[0, :2]
            if np.linalg.matrix_rank(xy_local, tol=1e-9) < 2:
                return None, f"Точки поверхности '{label}' вырождены (лежат на одной прямой или совпадают)."

    is_cut = (work_type == "cut")
    work_type_param = "grading" if is_two_surfaces else ("cut" if is_cut else "fill")
    pts_3d = np.array([[p.x, p.y, p.h] for p in points], dtype=float)

    return {
        "raw_bounds": raw_bounds,
        "bound_pts": bound_pts,
        "top_arr": top_arr,
        "bot_arr": bot_arr,
        "work_type_param": work_type_param,
        "tin_surface_param": "bottom" if is_cut else "top",
        "pts_3d": pts_3d,
    }, None


def apply_shifted_edge_extrapolation(
    res: dict,
    *,
    top_arr: np.ndarray,
    bot_arr: np.ndarray,
    bound_pts: Optional[np.ndarray],
    grid_resolution: float,
    work_type_param: str,
    min_overlap: float = 0.50,
    max_overlap: float = 0.9999,
) -> dict:
    """
    For two-surface surveys with slightly shifted edges (min_overlap <= overlap_ratio < max_overlap),
    recompute with edge extrapolation while preserving strict overlap metrics in the returned result.
    """
    try:
        strict_ratio = float(res.get("overlap_ratio", 1.0))
    except (TypeError, ValueError):
        return res
    if not (math.isfinite(strict_ratio) and min_overlap <= strict_ratio < max_overlap):
        return res

    from volume_engine import VolumeCalculator
    calc_ext = VolumeCalculator(
        top_points=top_arr,
        bottom_points=bot_arr,
        boundary_points=bound_pts,
        grid_resolution=grid_resolution,
        work_type=work_type_param,
        stitching=False,
        allow_extrapolation=True,
    )
    ext_res = calc_ext.calculate()
    if "error" in ext_res:
        return res

    ext_res["extrapolated"] = True
    ext_res["overlap_ratio"] = strict_ratio
    ext_res["strict_overlap_area_2d"] = float(res.get("area_2d", 0.0))
    ext_res["strict_v_net"] = float(res.get("v_net", 0.0))
    ext_res["boundary_area_2d"] = float(
        ext_res.get("boundary_area_2d", res.get("boundary_area_2d", ext_res.get("area_2d", 0.0)))
    )
    return ext_res
