# -*- coding: utf-8 -*-
"""
Модуль для расчета объемов между двумя поверхностями (TIN / Регулярная сетка),
сшитыми по точкам внешнего контура.
"""

import math
import numpy as np
from scipy.spatial import Delaunay, ConvexHull, QhullError
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator
import matplotlib.path as mpl_path
import matplotlib.tri as mtri
from typing import List, Tuple, Dict, Any, Optional

def polygon_area_2d(polygon: np.ndarray) -> float:
    """Вычисление 2D площади полигона по формуле Гаусса (Shoelace formula) с локальным сдвигом."""
    poly = np.asarray(polygon, dtype=np.float64)
    if poly.ndim != 2 or len(poly) < 3 or poly.shape[1] < 2:
        return 0.0
    if not np.all(np.isfinite(poly[:, :2])):
        raise ValueError("Координаты полигона содержат неконечные значения (NaN/Inf)")
    origin = poly[0, :2]
    x = poly[:, 0] - origin[0]
    y = poly[:, 1] - origin[1]
    return float(0.5 * np.abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))))

def validate_simple_polygon_2d(polygon: np.ndarray) -> Optional[str]:
    """Проверяет, что 2D полигон является простым (без самопересечений, обратных проходов и вырождения).

    Поддерживает закрытый формат с дублированной первой/последней вершиной и вогнутые простые контуры
    в обеих ориентациях (CW/CCW). Возвращает None, если полигон валиден, иначе текст ошибки.
    """
    try:
        poly = np.asarray(polygon, dtype=np.float64)
    except Exception:
        return "Контур границы имеет недопустимый формат"
    if poly.ndim != 2 or poly.shape[1] < 2:
        return "Контур границы должен быть двумерным массивом координат"
    pts = poly[:, :2]
    if len(pts) < 3:
        return "Контур границы должен содержать минимум 3 вершины"
    if not np.all(np.isfinite(pts)):
        return "Координаты контура содержат неконечные значения (NaN/Inf)"

    origin = pts[0]
    p = pts - origin
    scale = max(1.0, float(np.max(np.abs(p))))
    eps_len = 1e-12 * scale
    eps_cross = 1e-12 * (scale ** 2)

    # Допускаем закрытое кольцо с повторением первой вершины в конце
    if len(p) > 3 and float(np.hypot(p[-1, 0] - p[0, 0], p[-1, 1] - p[0, 1])) <= eps_len:
        p = p[:-1]

    n = len(p)
    if n < 3:
        return "Контур границы должен содержать минимум 3 различных вершины"

    # Проверка ненулевых рёбер
    for i in range(n):
        j = (i + 1) % n
        if float(np.hypot(p[j, 0] - p[i, 0], p[j, 1] - p[i, 1])) <= eps_len:
            return "Контур границы содержит совпадающие соседние вершины"

    def _orient(a, b, c) -> float:
        return float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))

    def _on_segment(a, b, c) -> bool:
        return (
            min(a[0], b[0]) - eps_len <= c[0] <= max(a[0], b[0]) + eps_len
            and min(a[1], b[1]) - eps_len <= c[1] <= max(a[1], b[1]) + eps_len
        )

    def _segments_intersect(a, b, c, d) -> bool:
        o1 = _orient(a, b, c)
        o2 = _orient(a, b, d)
        o3 = _orient(c, d, a)
        o4 = _orient(c, d, b)
        if ((o1 > eps_cross and o2 < -eps_cross) or (o1 < -eps_cross and o2 > eps_cross)) and \
           ((o3 > eps_cross and o4 < -eps_cross) or (o3 < -eps_cross and o4 > eps_cross)):
            return True
        if abs(o1) <= eps_cross and _on_segment(a, b, c):
            return True
        if abs(o2) <= eps_cross and _on_segment(a, b, d):
            return True
        if abs(o3) <= eps_cross and _on_segment(c, d, a):
            return True
        if abs(o4) <= eps_cross and _on_segment(c, d, b):
            return True
        return False

    # Соседние рёбра не должны складываться обратно друг на друга (повторный проход по ребру)
    for i in range(n):
        a = p[i]
        b = p[(i + 1) % n]
        c = p[(i + 2) % n]
        if abs(_orient(a, b, c)) <= eps_cross:
            v1 = b - a
            v2 = c - b
            if float(v1[0] * v2[0] + v1[1] * v2[1]) < -eps_cross:
                return "Самопересекающийся или некорректный контур границы (повторный обратный проход по ребру)"

    # Несоседние рёбра не должны пересекаться или касаться
    for i in range(n):
        a = p[i]
        b = p[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c = p[j]
            d = p[(j + 1) % n]
            if _segments_intersect(a, b, c, d):
                return "Самопересекающийся контур границы: несоседние стороны пересекаются или касаются"

    if polygon_area_2d(p) <= 1e-12:
        return "Вырожденный или нулевой по площади контур"
    return None

def calculate_tri_surface_area_3d(points: np.ndarray, simplices: np.ndarray) -> float:
    """Вычисление 3D площади триангулированной поверхности (векторизованный вариант)."""
    if len(simplices) == 0 or len(points) < 3:
        return 0.0
    v1 = points[simplices[:, 1]] - points[simplices[:, 0]]
    v2 = points[simplices[:, 2]] - points[simplices[:, 0]]
    return float(0.5 * np.sum(np.linalg.norm(np.cross(v1, v2), axis=1)))

def calculate_grid_surface_area_3d(z_grid: np.ndarray,
                                     res: float,
                                     inside_mask: np.ndarray,
                                     area_2d: float,
                                     dx: Optional[float] = None,
                                     dy: Optional[float] = None) -> float:
    """Вычисление 3D площади поверхности на регулярной (в т.ч. анизотропной) сетке."""
    if z_grid is None or len(z_grid) == 0 or area_2d <= 0:
        return float(area_2d)

    step_x = float(res if dx is None else dx)
    step_y = float(res if dy is None else dy)
    if step_x <= 0 or step_y <= 0:
        return float(area_2d)

    if inside_mask is not None and inside_mask.ndim == 1 and z_grid is not None:
        inside_mask = inside_mask.reshape(z_grid.shape)

    # Маска ячеек сетки, где все 4 вершины находятся внутри полигона контура
    quad_mask = (inside_mask[:-1, :-1] & inside_mask[:-1, 1:] &
                 inside_mask[1:, :-1] & inside_mask[1:, 1:])

    z00 = z_grid[:-1, :-1]
    z01 = z_grid[:-1, 1:]
    z10 = z_grid[1:, :-1]
    z11 = z_grid[1:, 1:]

    valid = (quad_mask & np.isfinite(z00) & np.isfinite(z01) &
             np.isfinite(z10) & np.isfinite(z11))

    n_valid = int(np.sum(valid))
    if n_valid == 0:
        return float(area_2d)

    area_xy = step_x * step_y
    dz_x1 = z01[valid] - z00[valid]
    dz_y1 = z11[valid] - z01[valid]
    tri1_area = 0.5 * np.sqrt((dz_x1 * step_y)**2 + (dz_y1 * step_x)**2 + area_xy**2)

    dz_x2 = z11[valid] - z10[valid]
    dz_y2 = z10[valid] - z00[valid]
    tri2_area = 0.5 * np.sqrt((dz_x2 * step_y)**2 + (dz_y2 * step_x)**2 + area_xy**2)

    raw_3d_sum = float(np.sum(tri1_area + tri2_area))
    effective_2d = float(n_valid * area_xy)
    scale = (area_2d / effective_2d) if effective_2d > 0 else 1.0
    return max(float(area_2d), raw_3d_sum * scale)

def remove_duplicate_points_2d(pts: np.ndarray, tol: float = 0.001) -> np.ndarray:
    """Удаляет близкие дубликаты точек в плане (XY)."""
    if len(pts) == 0:
        return pts
    rounded = np.round(pts[:, :2] / tol) * tol
    _, u_indices = np.unique(rounded, axis=0, return_index=True)
    return pts[np.sort(u_indices)]

class VolumeCalculator:
    def __init__(self,
                 top_points: np.ndarray,
                 bottom_points: np.ndarray,
                 boundary_points: Optional[np.ndarray] = None,
                 grid_resolution: float = 0.2,
                 work_type: str = "auto",
                 stitching: bool = True,
                 allow_extrapolation: bool = False):
        """
        top_points: Nx3 массив точек верхней поверхности (X, Y, H)
        bottom_points: Mx3 массив точек нижней поверхности (X, Y, H)
        boundary_points: Kx3 массив точек контура в порядке обхода (X, Y, H)
        grid_resolution: шаг расчетной сетки (в метрах)
        work_type: 'auto', 'cut' (выемка), 'fill' (насыпь), или 'grading' (две поверхности)
        stitching: True для сшивания рельефа по контуру (однофайловый режим),
                   False для двух независимых съемок/файлов (точки верха и низа строго изолированы).
        allow_extrapolation: при stitching=False разрешать ли экстраполяцию NearestND вне общей области перекрытия.
        """
        self.stitching = stitching
        self.allow_extrapolation = bool(allow_extrapolation)
        self.raw_top = np.asarray(top_points, dtype=np.float64) if len(top_points) > 0 else np.empty((0, 3))
        self.raw_bottom = np.asarray(bottom_points, dtype=np.float64) if len(bottom_points) > 0 else np.empty((0, 3))
        res_val = float(grid_resolution)
        if not math.isfinite(res_val) or res_val <= 0:
            raise ValueError("Шаг расчетной сетки должен быть конечным положительным числом")
        self.grid_resolution = max(0.01, res_val)

        if len(self.raw_top) > 0 and not np.all(np.isfinite(self.raw_top)):
            raise ValueError("Точки верхней поверхности содержат неконечные значения (NaN/Inf)")
        if len(self.raw_bottom) > 0 and not np.all(np.isfinite(self.raw_bottom)):
            raise ValueError("Точки нижней поверхности содержат неконечные значения (NaN/Inf)")

        all_pts = []
        if len(self.raw_top) > 0:
            all_pts.append(self.raw_top)
        if len(self.raw_bottom) > 0:
            all_pts.append(self.raw_bottom)

        if not all_pts:
            raise ValueError("Нет точек для расчета объема")

        all_pts_arr = np.vstack(all_pts)

        # Определение внешнего контура
        if boundary_points is not None and len(boundary_points) >= 3:
            b_arr = np.asarray(boundary_points, dtype=np.float64)
            if not np.all(np.isfinite(b_arr)):
                raise ValueError("Точки контура содержат неконечные значения (NaN/Inf)")
            if b_arr.ndim == 2 and b_arr.shape[1] == 2:
                mean_z = float(np.mean(all_pts_arr[:, 2]))
                b_arr = np.hstack([b_arr, np.full((len(b_arr), 1), mean_z)])
            self.boundary = b_arr
            all_pts_arr = np.vstack([all_pts_arr, self.boundary])
        else:
            # Автоматическая выпуклая оболочка
            hull = ConvexHull(all_pts_arr[:, :2] - [float(np.min(all_pts_arr[:, 0])), float(np.min(all_pts_arr[:, 1]))])
            self.boundary = all_pts_arr[hull.vertices]

        # Локальный сдвиг координат для защиты от потери точности float
        self.x0 = float(np.min(all_pts_arr[:, 0]))
        self.y0 = float(np.min(all_pts_arr[:, 1]))

        mean_bound = float(np.mean(self.boundary[:, 2]))

        # Формирование поверхностей и определение типа земляных работ
        if not self.stitching:
            # Режим двух независимых поверхностей (из раздельных файлов Верх/Низ):
            # Точки верха и низа гарантированно и строго остаются в своих массивах без искажения контуром!
            mean_top = float(np.mean(self.raw_top[:, 2])) if len(self.raw_top) > 0 else 0.0
            mean_bot = float(np.mean(self.raw_bottom[:, 2])) if len(self.raw_bottom) > 0 else 0.0
            if work_type == "auto":
                self.work_type = "fill" if mean_top >= mean_bot else "cut"
            else:
                self.work_type = work_type

            self.top_surface_pts = self.raw_top.copy() if len(self.raw_top) > 0 else self.boundary.copy()
            self.bottom_surface_pts = self.raw_bottom.copy() if len(self.raw_bottom) > 0 else self.boundary.copy()

        else:
            # Режим со сшиванием по внешнему контуру (однофайловый режим)
            if work_type == "auto":
                if len(self.raw_bottom) > 0 and len(self.raw_top) == 0:
                    mean_bot = float(np.mean(self.raw_bottom[:, 2]))
                    work_type = "cut" if mean_bot < mean_bound - 1e-4 else "fill"
                elif len(self.raw_top) > 0 and len(self.raw_bottom) == 0:
                    mean_top = float(np.mean(self.raw_top[:, 2]))
                    work_type = "cut" if mean_top < mean_bound - 1e-4 else "fill"
                elif len(self.raw_top) > 0 and len(self.raw_bottom) > 0:
                    mean_top = float(np.mean(self.raw_top[:, 2]))
                    mean_bot = float(np.mean(self.raw_bottom[:, 2]))
                    if mean_top < mean_bound and mean_bot < mean_bound:
                        work_type = "cut"
                    elif mean_top > mean_bound and mean_bot > mean_bound:
                        work_type = "fill"
                    else:
                        work_type = "grading"
                else:
                    work_type = "fill"

            self.work_type = work_type

            # Формирование верхней и нижней поверхностей при сшивании по контуру:
            if self.work_type == "cut":
                if len(self.raw_top) > 0 and len(self.raw_bottom) == 0 and float(np.mean(self.raw_top[:, 2])) < mean_bound - 1e-4:
                    self.bottom_surface_pts = np.vstack([self.raw_top, self.boundary])
                    self.top_surface_pts = self.boundary.copy()
                else:
                    self.top_surface_pts = np.vstack([self.raw_top, self.boundary]) if len(self.raw_top) > 0 else self.boundary.copy()
                    self.bottom_surface_pts = np.vstack([self.raw_bottom, self.boundary]) if len(self.raw_bottom) > 0 else self.boundary.copy()

            elif self.work_type == "fill":
                if len(self.raw_bottom) > 0 and len(self.raw_top) == 0 and float(np.mean(self.raw_bottom[:, 2])) > mean_bound + 1e-4:
                    self.top_surface_pts = np.vstack([self.raw_bottom, self.boundary])
                    self.bottom_surface_pts = self.boundary.copy()
                else:
                    self.top_surface_pts = np.vstack([self.raw_top, self.boundary]) if len(self.raw_top) > 0 else self.boundary.copy()
                    self.bottom_surface_pts = np.vstack([self.raw_bottom, self.boundary]) if len(self.raw_bottom) > 0 else self.boundary.copy()

            else:
                self.top_surface_pts = np.vstack([self.raw_top, self.boundary]) if len(self.raw_top) > 0 else self.boundary.copy()
                self.bottom_surface_pts = np.vstack([self.raw_bottom, self.boundary]) if len(self.raw_bottom) > 0 else self.boundary.copy()

        self.top_surface_pts = remove_duplicate_points_2d(self.top_surface_pts)
        self.bottom_surface_pts = remove_duplicate_points_2d(self.bottom_surface_pts)
    # ── Вспомогательные методы (вынесены из дублирующегося кода) ──────────

    def _build_grid(self, poly_2d: np.ndarray):
        """Строит регулярную сетку внутри полигона контура.

        Returns:
            (grid_x, grid_y, inside_mask, inside_pts, res) или None при ошибке.
        """
        min_x, min_y = np.min(poly_2d, axis=0)
        max_x, max_y = np.max(poly_2d, axis=0)
        span_max = max(max_x - min_x, max_y - min_y)

        res = self.grid_resolution
        if span_max / res > 500:
            res = span_max / 500.0
        if span_max / res < 20:
            res = max(0.01, span_max / 50.0)

        span_x = max_x - min_x
        span_y = max_y - min_y
        nx = max(20, int(np.ceil(span_x / res))) if span_x > 0 else 1
        ny = max(20, int(np.ceil(span_y / res))) if span_y > 0 else 1
        dx = span_x / nx if span_x > 0 else res
        dy = span_y / ny if span_y > 0 else res

        # Центры ячеек сетки (midpoint Riemann): ни одна точка не попадает на внешнюю границу контура
        gx = min_x + (np.arange(nx) + 0.5) * dx
        gy = min_y + (np.arange(ny) + 0.5) * dy

        grid_x, grid_y = np.meshgrid(gx, gy)
        grid_pts = np.column_stack((grid_x.ravel(), grid_y.ravel()))

        path = mpl_path.Path(poly_2d - [self.x0, self.y0])
        inside_mask = path.contains_points(grid_pts - [self.x0, self.y0])
        inside_pts = grid_pts[inside_mask]

        return grid_x, grid_y, inside_mask, inside_pts, res, dx, dy

    @staticmethod
    def _is_convex_polygon_2d(poly_2d: np.ndarray) -> bool:
        """Проверяет, является ли 2D полигон выпуклым (одинаковый знак всех векторных произведений)."""
        if poly_2d is None or len(poly_2d) < 3:
            return False
        p = np.asarray(poly_2d[:, :2], dtype=np.float64)
        p0 = p[0]
        p_local = p - p0
        scale = max(1.0, float(np.max(np.abs(p_local))))
        tol = 1e-12 * (scale ** 2)
        n = len(p_local)
        sign = 0
        for i in range(n):
            v1 = p_local[(i + 1) % n] - p_local[i]
            v2 = p_local[(i + 2) % n] - p_local[(i + 1) % n]
            cross = float(v1[0] * v2[1] - v1[1] * v2[0])
            if abs(cross) <= tol:
                continue
            cur = 1 if cross > 0 else -1
            if sign == 0:
                sign = cur
            elif sign != cur:
                return False
        return sign != 0

    @staticmethod
    def _convex_hull_overlap_area_2d(*point_sets: np.ndarray) -> float:
        """Вычисляет точную 2D площадь пересечения выпуклых оболочек нескольких наборов точек (Sutherland–Hodgman)."""
        if len(point_sets) < 2:
            return 0.0

        def _ensure_ccw(poly: np.ndarray) -> np.ndarray:
            p0 = poly[0]
            x = poly[:, 0] - p0[0]
            y = poly[:, 1] - p0[1]
            signed = 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
            return poly if signed >= 0 else poly[::-1]

        def _cross(o, a, b):
            return float((a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]))

        hulls: List[np.ndarray] = []
        for pts in point_sets:
            if pts is None or len(pts) < 3:
                return 0.0
            try:
                h = ConvexHull(pts[:, :2])
            except (QhullError, ValueError):
                return 0.0
            hulls.append(_ensure_ccw(pts[h.vertices, :2]))

        output = [p for p in hulls[0]]
        for clipper in hulls[1:]:
            m = len(clipper)
            for i in range(m):
                c1 = clipper[i]
                c2 = clipper[(i + 1) % m]
                input_list = output
                output = []
                if not input_list:
                    return 0.0
                s = input_list[-1]
                for e in input_list:
                    ce = _cross(c1, c2, e)
                    cs = _cross(c1, c2, s)
                    if ce >= 0:
                        if cs < 0:
                            denom = (s[0] - e[0]) * (c1[1] - c2[1]) - (s[1] - e[1]) * (c1[0] - c2[0])
                            if abs(denom) > 1e-18:
                                t = ((s[0] - c1[0]) * (c1[1] - c2[1]) - (s[1] - c1[1]) * (c1[0] - c2[0])) / denom
                                output.append(s + t * (e - s))
                        output.append(e)
                    elif cs >= 0:
                        denom = (s[0] - e[0]) * (c1[1] - c2[1]) - (s[1] - e[1]) * (c1[0] - c2[0])
                        if abs(denom) > 1e-18:
                            t = ((s[0] - c1[0]) * (c1[1] - c2[1]) - (s[1] - c1[1]) * (c1[0] - c2[0])) / denom
                            output.append(s + t * (e - s))
                    s = e

        if len(output) < 3:
            return 0.0
        return polygon_area_2d(np.asarray(output, dtype=np.float64))

    @staticmethod
    def _strict_inside_hull_mask(pts_2d: np.ndarray, query_pts: np.ndarray) -> np.ndarray:
        """Возвращает маску точек query_pts, лежащих строго внутри выпуклой оболочки pts_2d (без границы)."""
        if len(pts_2d) < 3 or len(query_pts) == 0:
            return np.zeros(len(query_pts), dtype=bool)
        origin = np.mean(pts_2d, axis=0)
        pts_local = pts_2d - origin
        q_local = query_pts - origin
        scale = max(1.0, float(np.max(np.abs(pts_local))))
        hull = ConvexHull(pts_local)
        normals = hull.equations[:, :2]
        offsets = hull.equations[:, 2]
        tol = 1e-10 * scale
        return np.all((q_local @ normals.T) + offsets < -tol, axis=1)

    @staticmethod
    def _interpolate_surface(pts_2d: np.ndarray, pts_z: np.ndarray,
                              query_pts: np.ndarray) -> np.ndarray:
        """Интерполирует поверхность: LinearND с fallback на NearestND для NaN."""
        z = LinearNDInterpolator(pts_2d, pts_z)(query_pts)
        nan_mask = np.isnan(z)
        if np.any(nan_mask):
            z[nan_mask] = NearestNDInterpolator(pts_2d, pts_z)(query_pts[nan_mask])
        return z

    def _integrate_volume(self, dh: np.ndarray, effective_cell_area: float):
        """Интегрирует объём из разности высот.

        Returns:
            (v_fill, v_cut, v_net)
        """
        if not self.stitching:
            # Для двух независимых поверхностей dh = z_top - z_bot всегда знаковая:
            # положительная часть — насыпь, отрицательная — выемка.
            fill_m = dh > 0
            cut_m = dh < 0
            v_fill = float(np.sum(dh[fill_m]) * effective_cell_area)
            v_cut = float(np.sum(-dh[cut_m]) * effective_cell_area)
            return v_fill, v_cut, v_fill - v_cut
        if self.work_type == "cut":
            v_cut = float(np.sum(np.maximum(dh, 0.0)) * effective_cell_area)
            return 0.0, v_cut, -v_cut
        elif self.work_type == "fill":
            v_fill = float(np.sum(np.maximum(dh, 0.0)) * effective_cell_area)
            return v_fill, 0.0, v_fill
        else:
            fill_m = dh > 0
            cut_m = dh < 0
            v_fill = float(np.sum(dh[fill_m]) * effective_cell_area)
            v_cut = float(np.sum(-dh[cut_m]) * effective_cell_area)
            return v_fill, v_cut, v_fill - v_cut

    @staticmethod
    def _fill_cartogram_grids(grid_shape, inside_mask, z_top, z_bot, dh):
        """Заполняет 2D-матрицы для визуализации картограммы."""
        z_top_full = np.full(grid_shape, np.nan)
        z_bot_full = np.full(grid_shape, np.nan)
        dh_full = np.full(grid_shape, np.nan)

        inside_indices = np.where(inside_mask)[0]
        rows = inside_indices // grid_shape[1]
        cols = inside_indices % grid_shape[1]

        z_top_full[rows, cols] = z_top
        z_bot_full[rows, cols] = z_bot
        dh_full[rows, cols] = dh
        return z_top_full, z_bot_full, dh_full

    # ── Основные методы расчёта ────────────────────────────────────────

    def calculate(self) -> Dict[str, Any]:
        """
        Вычисляет объем методом численного интегрирования по регулярной сетке и TIN.
        """
        poly_2d = self.boundary[:, :2]
        poly_err = validate_simple_polygon_2d(poly_2d)
        if poly_err is not None:
            return {"error": poly_err}
        area_2d = polygon_area_2d(poly_2d)
        if not math.isfinite(area_2d) or area_2d <= 1e-12:
            return {"error": "Вырожденный или нулевой по площади контур"}

        grid_x, grid_y, inside_mask, inside_pts, res, dx, dy = self._build_grid(poly_2d)

        if len(inside_pts) == 0:
            return {"error": "Внутри контура не найдено точек расчетной сетки"}

        top_local_2d = self.top_surface_pts[:, :2] - [self.x0, self.y0]
        bot_local_2d = self.bottom_surface_pts[:, :2] - [self.x0, self.y0]
        grid_local_inside = inside_pts - [self.x0, self.y0]

        strict_overlap_mode = (
            not self.stitching
            and not self.allow_extrapolation
            and len(self.raw_top) > 0
            and len(self.raw_bottom) > 0
        )

        # Интерполяция обеих поверхностей
        extrapolated = False
        overlap_ratio = 1.0
        boundary_area_2d = area_2d

        if strict_overlap_mode:
            if len(top_local_2d) < 3 or len(bot_local_2d) < 3:
                return {"error": "Для сравнения независимых поверхностей необходимо минимум 3 точки в каждой поверхности"}
            try:
                in_top = self._strict_inside_hull_mask(top_local_2d, grid_local_inside)
                in_bot = self._strict_inside_hull_mask(bot_local_2d, grid_local_inside)
                z_top = LinearNDInterpolator(top_local_2d, self.top_surface_pts[:, 2])(grid_local_inside)
                z_bot = LinearNDInterpolator(bot_local_2d, self.bottom_surface_pts[:, 2])(grid_local_inside)
            except (QhullError, ValueError) as exc:
                return {"error": f"Не удалось триангулировать независимые поверхности: {exc}"}

            valid_mask = in_top & in_bot & np.isfinite(z_top) & np.isfinite(z_bot)
            if not np.any(valid_mask):
                poly_local_2d = poly_2d - [self.x0, self.y0]
                if not self._is_convex_polygon_2d(poly_local_2d):
                    return {"error": "Нет совместных расчётных узлов внутри заданного невыпуклого контура; проверьте геометрию контура и покрытия поверхностей"}
                geom_overlap = self._convex_hull_overlap_area_2d(top_local_2d, bot_local_2d, poly_local_2d)
                if geom_overlap > 1e-12:
                    return {"error": f"Недостаточное разрешение сетки для захвата узкой области перекрытия (~{geom_overlap:.4f} м²); уменьшите шаг сетки"}
                return {"error": "Поверхности не имеют общей области перекрытия внутри заданного контура (нет точек совместного покрытия)"}

            z_top = np.where(valid_mask, z_top, np.nan)
            z_bot = np.where(valid_mask, z_bot, np.nan)
            dh = np.where(valid_mask, z_top - z_bot, np.nan)
            dh_valid = dh[valid_mask]
            effective_cell_area = area_2d / len(inside_pts)
            overlap_ratio = float(np.sum(valid_mask)) / float(len(inside_pts))
            eval_area_2d = area_2d * overlap_ratio
            num_eval_pts = int(np.sum(valid_mask))
        else:
            z_top = self._interpolate_surface(top_local_2d, self.top_surface_pts[:, 2], grid_local_inside)
            z_bot = self._interpolate_surface(bot_local_2d, self.bottom_surface_pts[:, 2], grid_local_inside)
            extrapolated = bool(not self.stitching and self.allow_extrapolation)
            if not (np.all(np.isfinite(z_top)) and np.all(np.isfinite(z_bot))):
                return {"error": "Интерполяция поверхностей дала неконечные значения (NaN/Inf)"}
            dh = z_top - z_bot
            dh_valid = dh
            effective_cell_area = area_2d / len(inside_pts)
            eval_area_2d = area_2d
            num_eval_pts = len(inside_pts)

        v_fill, v_cut, v_net = self._integrate_volume(dh_valid, effective_cell_area)
        if not (math.isfinite(v_fill) and math.isfinite(v_cut) and math.isfinite(v_net)):
            return {"error": "Расчет объемов дал неконечный результат (NaN/Inf)"}

        avg_thickness = float(np.mean(dh_valid))
        max_thickness = float(np.max(dh_valid)) if len(dh_valid) > 0 else 0.0
        min_thickness = float(np.min(dh_valid)) if len(dh_valid) > 0 else 0.0

        z_top_full, z_bot_full, dh_full = self._fill_cartogram_grids(
            grid_x.shape, inside_mask, z_top, z_bot, dh)

        top_area_3d = calculate_grid_surface_area_3d(z_top_full, res, inside_mask, eval_area_2d, dx=dx, dy=dy)
        bot_area_3d = calculate_grid_surface_area_3d(z_bot_full, res, inside_mask, eval_area_2d, dx=dx, dy=dy)

        return {
            "v_net": v_net,
            "v_fill": v_fill,
            "v_cut": v_cut,
            "area_2d": eval_area_2d,
            "boundary_area_2d": boundary_area_2d,
            "overlap_ratio": overlap_ratio,
            "extrapolated": extrapolated,
            "top_area_3d": top_area_3d,
            "bot_area_3d": bot_area_3d,
            "avg_thickness": avg_thickness,
            "max_thickness": max_thickness,
            "min_thickness": min_thickness,
            "grid_resolution": res,
            "grid_dx": float(dx),
            "grid_dy": float(dy),
            "cell_area": float(effective_cell_area),
            "num_grid_points": num_eval_pts,
            "grid_x": grid_x,
            "grid_y": grid_y,
            "inside_mask": inside_mask.reshape(grid_x.shape),
            "z_top_grid": z_top_full,
            "z_bot_grid": z_bot_full,
            "dh_grid": dh_full,
            "top_surface_pts": self.top_surface_pts,
            "bottom_surface_pts": self.bottom_surface_pts,
            "boundary": self.boundary,
            "work_type": self.work_type,
            "stitching": bool(self.stitching),
        }

    def calculate_with_custom_tin(self,
                                   pts_2d: np.ndarray,
                                   simplices: np.ndarray,
                                   excluded_simplex_indices: set = None,
                                   pts_3d: np.ndarray = None,
                                   tin_surface: str = "auto") -> Dict[str, Any]:
        """
        Вычисляет объём методом TIN-интеграции и строит регулярную сетку для картограммы
        и 3D визуализации с точным учётом пользовательской триангуляции (в т.ч. переброшенных рёбер).

        pts_2d: Nx2 массив XY-координат всех точек
        simplices: Mx3 массив индексов вершин треугольников
        excluded_simplex_indices: набор индексов треугольников, которые исключаются из расчёта
        pts_3d: Nx3 массив XYZ-координат всех точек
        tin_surface: 'auto', 'top' (насыпь), 'bottom' (выемка)
        """
        if excluded_simplex_indices is None:
            excluded_simplex_indices = set()

        if pts_3d is None:
            if pts_2d.shape[1] >= 3:
                pts_3d = pts_2d
                pts_2d = pts_3d[:, :2]
            else:
                pts_3d = self.top_surface_pts

        if tin_surface == "auto":
            tin_surface = "bottom" if self.work_type == "cut" else "top"

        poly_2d = self.boundary[:, :2]
        poly_err = validate_simple_polygon_2d(poly_2d)
        if poly_err is not None:
            return {"error": poly_err}
        area_2d = polygon_area_2d(poly_2d)
        if not math.isfinite(area_2d) or area_2d <= 1e-12:
            return {"error": "Вырожденный или нулевой по площади контур"}
        if not np.all(np.isfinite(pts_2d)) or not np.all(np.isfinite(pts_3d)):
            return {"error": "Точки TIN содержат неконечные значения (NaN/Inf)"}
        path = mpl_path.Path(poly_2d)

        # Отбираем активные треугольники внутри контура (векторизованный вариант)
        n_simplices = len(simplices)
        if n_simplices == 0:
            return {"error": "Нет активных треугольников внутри контура для расчета"}

        # Маска исключённых треугольников
        excluded_mask = np.array([i in excluded_simplex_indices for i in range(n_simplices)], dtype=bool)

        # Центроиды всех треугольников
        centroids = np.mean(pts_2d[simplices], axis=1)  # (M, 2)
        inside_centroids = path.contains_points(centroids)

        # Площади треугольников (фильтрация вырожденных)
        p0 = pts_2d[simplices[:, 0]]
        p1 = pts_2d[simplices[:, 1]]
        p2 = pts_2d[simplices[:, 2]]
        areas = 0.5 * np.abs((p1[:, 0] - p0[:, 0]) * (p2[:, 1] - p0[:, 1]) -
                              (p1[:, 1] - p0[:, 1]) * (p2[:, 0] - p0[:, 0]))

        active_mask = ~excluded_mask & inside_centroids & (areas >= 1e-10)
        active_simplices = simplices[active_mask]

        active_simplices = np.asarray(active_simplices, dtype=int)

        if len(active_simplices) == 0:
            return {"error": "Нет активных треугольников внутри контура для расчета"}

        grid_x, grid_y, inside_mask, inside_pts, res, dx, dy = self._build_grid(poly_2d)

        if len(inside_pts) == 0:
            return {"error": "Внутри контура не найдено точек расчетной сетки"}

        grid_local_inside = inside_pts - [self.x0, self.y0]
        strict_overlap_mode = (
            not self.stitching
            and not self.allow_extrapolation
            and len(self.raw_top) > 0
            and len(self.raw_bottom) > 0
        )
        extrapolated = bool(not self.stitching and self.allow_extrapolation)
        boundary_area_2d = area_2d
        overlap_ratio = 1.0
        opp_interior_mask = np.ones(len(inside_pts), dtype=bool)
        tin_interior_mask = np.ones(len(inside_pts), dtype=bool)
        active_u = np.unique(active_simplices)
        full_tin_area_3d = float(calculate_tri_surface_area_3d(pts_3d, active_simplices))

        if tin_surface == "bottom":
            # Выемка: пользовательский TIN описывает НИЖНЮЮ поверхность (дно и откосы котлована)
            try:
                triang_bot = mtri.Triangulation(pts_2d[:, 0], pts_2d[:, 1], active_simplices)
                interp_bot = mtri.LinearTriInterpolator(triang_bot, pts_3d[:, 2])
                z_bot = interp_bot(inside_pts[:, 0], inside_pts[:, 1])
                if hasattr(z_bot, "filled"):
                    z_bot = z_bot.filled(np.nan)
            except Exception as exc:
                return {"error": f"Ошибка интерполяции пользовательского TIN (исключённые треугольники не изменены): {exc}"}

            if not strict_overlap_mode:
                nan_bot = np.isnan(z_bot)
                if np.any(nan_bot) and len(active_simplices) > 0:
                    is_in_excluded = np.zeros(len(inside_pts), dtype=bool)
                    if excluded_simplex_indices:
                        valid_ex = [idx for idx in excluded_simplex_indices if 0 <= idx < len(simplices)]
                        for ex_idx in valid_ex:
                            ex_path = mpl_path.Path(pts_2d[simplices[ex_idx]])
                            is_in_excluded |= ex_path.contains_points(inside_pts)
                    fill_mask = nan_bot & (~is_in_excluded)
                    if np.any(fill_mask):
                        near_bot = NearestNDInterpolator(pts_2d[active_u], pts_3d[active_u, 2])
                        z_bot[fill_mask] = near_bot(inside_pts[fill_mask, 0], inside_pts[fill_mask, 1])

            # Верхняя поверхность интерполируется по дневной поверхности (self.top_surface_pts)
            top_local_2d = self.top_surface_pts[:, :2] - [self.x0, self.y0]
            if strict_overlap_mode:
                if len(top_local_2d) < 3 or len(active_u) < 3:
                    return {"error": "Для сравнения независимых поверхностей необходимо минимум 3 точки в каждой поверхности"}
                try:
                    tin_interior_mask = self._strict_inside_hull_mask(pts_2d[active_u], inside_pts)
                    opp_interior_mask = self._strict_inside_hull_mask(top_local_2d, grid_local_inside)
                    z_top = LinearNDInterpolator(top_local_2d, self.top_surface_pts[:, 2])(grid_local_inside)
                except (QhullError, ValueError) as exc:
                    return {"error": f"Не удалось триангулировать независимые поверхности: {exc}"}
            else:
                z_top = self._interpolate_surface(top_local_2d, self.top_surface_pts[:, 2], grid_local_inside)

            bot_area_3d = max(float(area_2d), full_tin_area_3d)

        else:
            # Насыпь: пользовательский TIN описывает ВЕРХНЮЮ поверхность (гребень и откосы насыпи)
            try:
                triang_top = mtri.Triangulation(pts_2d[:, 0], pts_2d[:, 1], active_simplices)
                interp_top = mtri.LinearTriInterpolator(triang_top, pts_3d[:, 2])
                z_top = interp_top(inside_pts[:, 0], inside_pts[:, 1])
                if hasattr(z_top, "filled"):
                    z_top = z_top.filled(np.nan)
            except Exception as exc:
                return {"error": f"Ошибка интерполяции пользовательского TIN (исключённые треугольники не изменены): {exc}"}

            if not strict_overlap_mode:
                nan_top = np.isnan(z_top)
                if np.any(nan_top) and len(active_simplices) > 0:
                    is_in_excluded = np.zeros(len(inside_pts), dtype=bool)
                    if excluded_simplex_indices:
                        valid_ex = [idx for idx in excluded_simplex_indices if 0 <= idx < len(simplices)]
                        for ex_idx in valid_ex:
                            ex_path = mpl_path.Path(pts_2d[simplices[ex_idx]])
                            is_in_excluded |= ex_path.contains_points(inside_pts)
                    fill_mask = nan_top & (~is_in_excluded)
                    if np.any(fill_mask):
                        near_top = NearestNDInterpolator(pts_2d[active_u], pts_3d[active_u, 2])
                        z_top[fill_mask] = near_top(inside_pts[fill_mask, 0], inside_pts[fill_mask, 1])

            # Нижняя поверхность интерполируется по основанию (self.bottom_surface_pts)
            bot_local_2d = self.bottom_surface_pts[:, :2] - [self.x0, self.y0]
            if strict_overlap_mode:
                if len(bot_local_2d) < 3 or len(active_u) < 3:
                    return {"error": "Для сравнения независимых поверхностей необходимо минимум 3 точки в каждой поверхности"}
                try:
                    tin_interior_mask = self._strict_inside_hull_mask(pts_2d[active_u], inside_pts)
                    opp_interior_mask = self._strict_inside_hull_mask(bot_local_2d, grid_local_inside)
                    z_bot = LinearNDInterpolator(bot_local_2d, self.bottom_surface_pts[:, 2])(grid_local_inside)
                except (QhullError, ValueError) as exc:
                    return {"error": f"Не удалось триангулировать независимые поверхности: {exc}"}
            else:
                z_bot = self._interpolate_surface(bot_local_2d, self.bottom_surface_pts[:, 2], grid_local_inside)

            top_area_3d = max(float(area_2d), full_tin_area_3d)

        # Разность высот мощности слоя ΔH
        valid_mask = np.isfinite(z_top) & np.isfinite(z_bot)
        if strict_overlap_mode:
            valid_mask = valid_mask & tin_interior_mask & opp_interior_mask

        if not np.any(valid_mask):
            if strict_overlap_mode:
                tin_local_2d = pts_2d[active_u] - [self.x0, self.y0]
                opp_local_2d = (self.top_surface_pts if tin_surface == "bottom" else self.bottom_surface_pts)[:, :2] - [self.x0, self.y0]
                poly_local_2d = poly_2d - [self.x0, self.y0]
                if not self._is_convex_polygon_2d(poly_local_2d):
                    return {"error": "Нет совместных расчётных узлов внутри заданного невыпуклого контура; проверьте геометрию контура и покрытия поверхностей"}
                geom_overlap = self._convex_hull_overlap_area_2d(tin_local_2d, opp_local_2d, poly_local_2d)
                if geom_overlap > 1e-12:
                    return {"error": f"Недостаточное разрешение сетки для захвата узкой области перекрытия (~{geom_overlap:.4f} м²); уменьшите шаг сетки"}
                return {"error": "Поверхности не имеют общей области перекрытия внутри заданного контура (нет точек совместного покрытия)"}
            return {"error": "Не удалось вычислить мощность слоя в точках сетки"}

        z_top = np.where(valid_mask, z_top, np.nan)
        z_bot = np.where(valid_mask, z_bot, np.nan)
        dh = np.where(valid_mask, z_top - z_bot, np.nan)

        effective_cell_area = area_2d / len(inside_pts)
        dh_valid = dh[valid_mask]
        if strict_overlap_mode:
            overlap_ratio = float(np.sum(valid_mask)) / float(len(inside_pts))
            eval_area_2d = area_2d * overlap_ratio
        else:
            eval_area_2d = area_2d

        v_fill, v_cut, v_net = self._integrate_volume(dh_valid, effective_cell_area)
        if not (math.isfinite(v_fill) and math.isfinite(v_cut) and math.isfinite(v_net)):
            return {"error": "Расчет объемов дал неконечный результат (NaN/Inf)"}

        avg_thickness = float(np.mean(dh_valid))
        max_thickness = float(np.max(dh_valid)) if len(dh_valid) > 0 else 0.0
        min_thickness = float(np.min(dh_valid)) if len(dh_valid) > 0 else 0.0

        z_top_full, z_bot_full, dh_full = self._fill_cartogram_grids(
            grid_x.shape, inside_mask, z_top, z_bot, dh)

        if strict_overlap_mode:
            top_area_3d = calculate_grid_surface_area_3d(z_top_full, res, inside_mask, eval_area_2d, dx=dx, dy=dy)
            bot_area_3d = calculate_grid_surface_area_3d(z_bot_full, res, inside_mask, eval_area_2d, dx=dx, dy=dy)
        elif tin_surface == "bottom":
            top_area_3d = calculate_grid_surface_area_3d(z_top_full, res, inside_mask, eval_area_2d, dx=dx, dy=dy)
        else:
            bot_area_3d = calculate_grid_surface_area_3d(z_bot_full, res, inside_mask, eval_area_2d, dx=dx, dy=dy)

        return {
            "v_net": v_net,
            "v_fill": v_fill,
            "v_cut": v_cut,
            "area_2d": eval_area_2d,
            "boundary_area_2d": boundary_area_2d,
            "overlap_ratio": overlap_ratio,
            "extrapolated": extrapolated,
            "full_tin_area_3d": full_tin_area_3d,
            "top_area_3d": top_area_3d,
            "bot_area_3d": bot_area_3d,
            "avg_thickness": avg_thickness,
            "max_thickness": max_thickness,
            "min_thickness": min_thickness,
            "grid_resolution": res,
            "grid_dx": float(dx),
            "grid_dy": float(dy),
            "cell_area": float(effective_cell_area),
            "num_grid_points": int(np.sum(valid_mask)),
            "grid_x": grid_x,
            "grid_y": grid_y,
            "inside_mask": inside_mask.reshape(grid_x.shape),
            "z_top_grid": z_top_full,
            "z_bot_grid": z_bot_full,
            "dh_grid": dh_full,
            "top_surface_pts": self.top_surface_pts,
            "bottom_surface_pts": self.bottom_surface_pts,
            "boundary": self.boundary,
            "num_triangles": len(active_simplices),
            "active_simplices": active_simplices,
            "pts_3d": pts_3d,
            "custom_tin": True,
            "has_excluded_triangles": bool(excluded_simplex_indices),
            "work_type": self.work_type,
            "tin_surface": tin_surface,
            "stitching": bool(self.stitching),
        }
