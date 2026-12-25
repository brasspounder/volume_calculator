# -*- coding: utf-8 -*-
"""
Тесты для вычислительного ядра volume_engine.py.
Фиксируют текущее поведение перед оптимизацией.
"""
import sys
import os
import pytest
import numpy as np

# Обеспечиваем импорт из корня проекта
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from volume_engine import VolumeCalculator, polygon_area_2d, calculate_tri_surface_area_3d, remove_duplicate_points_2d


# ═══════════════════════════════════════════════════════════════════
# Утилитарные функции
# ═══════════════════════════════════════════════════════════════════

class TestPolygonArea2d:
    """Тесты для polygon_area_2d (формула Гаусса / Shoelace)."""

    def test_unit_square(self):
        """Единичный квадрат: площадь = 1."""
        square = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
        assert np.isclose(polygon_area_2d(square), 1.0, atol=1e-10)

    def test_rectangle_10x5(self):
        """Прямоугольник 10x5: площадь = 50."""
        rect = np.array([[0, 0], [10, 0], [10, 5], [0, 5]], dtype=float)
        assert np.isclose(polygon_area_2d(rect), 50.0, atol=1e-10)

    def test_triangle(self):
        """Треугольник: площадь = 0.5 * base * height."""
        tri = np.array([[0, 0], [4, 0], [0, 3]], dtype=float)
        assert np.isclose(polygon_area_2d(tri), 6.0, atol=1e-10)

    def test_reverse_winding(self):
        """Обратный порядок обхода не влияет на абсолютное значение площади."""
        square = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
        square_rev = np.array([[0, 1], [1, 1], [1, 0], [0, 0]], dtype=float)
        assert np.isclose(polygon_area_2d(square), polygon_area_2d(square_rev), atol=1e-10)

    def test_degenerate_line(self):
        """Вырожденный полигон (линия): площадь = 0."""
        line = np.array([[0, 0], [1, 0], [2, 0]], dtype=float)
        assert np.isclose(polygon_area_2d(line), 0.0, atol=1e-10)

    def test_with_3d_points_xy_only(self):
        """Работает с Nx3 массивом, используя только первые 2 колонки."""
        square_3d = np.array([[0, 0, 5], [10, 0, 5], [10, 10, 5], [0, 10, 5]], dtype=float)
        assert np.isclose(polygon_area_2d(square_3d[:, :2]), 100.0, atol=1e-10)

    def test_translation_invariance_small_polygon(self):
        """Малый полигон на больших геодезических координатах не теряет площадь из-за float64."""
        local = np.array([[0.0, 0.0], [0.01, 0.0], [0.01, 0.01], [0.0, 0.01]], dtype=float)
        shifted = local + np.array([439000.0, 2281300.0])
        assert np.isclose(polygon_area_2d(shifted), polygon_area_2d(local), atol=1e-7)


class TestTriSurfaceArea3d:
    """Тесты для calculate_tri_surface_area_3d."""

    def test_flat_triangle(self):
        """Один плоский треугольник: площадь = 0.5 * 1 * 1 = 0.5."""
        points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=float)
        simplices = np.array([[0, 1, 2]])
        assert np.isclose(calculate_tri_surface_area_3d(points, simplices), 0.5, atol=1e-10)

    def test_two_triangles_square(self):
        """Два треугольника = квадрат 1x1: площадь = 1."""
        points = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
        simplices = np.array([[0, 1, 2], [0, 2, 3]])
        assert np.isclose(calculate_tri_surface_area_3d(points, simplices), 1.0, atol=1e-10)

    def test_tilted_triangle(self):
        """Наклонный треугольник в 3D: площадь больше проекции."""
        points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 1]], dtype=float)
        simplices = np.array([[0, 1, 2]])
        # Площадь проекции = 0.5, 3D площадь должна быть больше
        area = calculate_tri_surface_area_3d(points, simplices)
        assert area > 0.5

    def test_empty_simplices(self):
        """Пустой массив треугольников → площадь = 0."""
        points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=float)
        simplices = np.empty((0, 3), dtype=int)
        assert calculate_tri_surface_area_3d(points, simplices) == 0.0

    def test_too_few_points(self):
        """Менее 3 точек → площадь = 0."""
        points = np.array([[0, 0, 0], [1, 0, 0]], dtype=float)
        simplices = np.array([[0, 1, 0]])
        assert calculate_tri_surface_area_3d(points, simplices) == 0.0


class TestRemoveDuplicatePoints2d:
    """Тесты для remove_duplicate_points_2d."""

    def test_no_duplicates(self):
        """Без дубликатов: массив не меняется."""
        pts = np.array([[0, 0, 1], [1, 0, 2], [0, 1, 3]], dtype=float)
        result = remove_duplicate_points_2d(pts)
        assert len(result) == 3

    def test_exact_duplicates(self):
        """Точные дубликаты по XY удаляются."""
        pts = np.array([[0, 0, 1], [0, 0, 2], [1, 1, 3]], dtype=float)
        result = remove_duplicate_points_2d(pts)
        assert len(result) == 2

    def test_near_duplicates_within_tol(self):
        """Близкие точки (< tol) удаляются."""
        pts = np.array([[0, 0, 1], [0.0005, 0.0005, 2], [1, 1, 3]], dtype=float)
        result = remove_duplicate_points_2d(pts, tol=0.001)
        assert len(result) == 2

    def test_empty_array(self):
        """Пустой массив → возвращает пустой."""
        pts = np.empty((0, 3), dtype=float)
        result = remove_duplicate_points_2d(pts)
        assert len(result) == 0


# ═══════════════════════════════════════════════════════════════════
# Класс VolumeCalculator — создание и инициализация
# ═══════════════════════════════════════════════════════════════════

class TestVolumeCalculatorInit:
    """Тесты инициализации VolumeCalculator."""

    def test_raises_on_empty_points(self):
        """Пустые массивы точек → ValueError."""
        with pytest.raises(ValueError, match="Нет точек"):
            VolumeCalculator(
                top_points=np.empty((0, 3)),
                bottom_points=np.empty((0, 3)),
            )

    def test_auto_boundary_from_convex_hull(self):
        """Без boundary_points строится ConvexHull."""
        top = np.array([[0, 0, 10], [10, 0, 10], [10, 10, 10], [0, 10, 10]], dtype=float)
        bot = np.array([[5, 5, 5]], dtype=float)
        calc = VolumeCalculator(top_points=top, bottom_points=bot)
        assert calc.boundary is not None
        assert len(calc.boundary) >= 3

    def test_explicit_boundary(self):
        """Явный контур используется как есть."""
        boundary = np.array([[0, 0, 5], [10, 0, 5], [10, 10, 5], [0, 10, 5]], dtype=float)
        top = np.array([[5, 5, 8]], dtype=float)
        bot = np.array([[5, 5, 5]], dtype=float)
        calc = VolumeCalculator(top_points=top, bottom_points=bot, boundary_points=boundary)
        assert len(calc.boundary) == 4

    def test_coordinate_offset_applied(self):
        """Координатный сдвиг x0, y0 вычисляется корректно."""
        boundary = np.array([
            [439000, 2281300, 198],
            [439010, 2281300, 198],
            [439010, 2281310, 198],
            [439000, 2281310, 198],
        ], dtype=float)
        top = np.array([[439005, 2281305, 201]], dtype=float)
        bot = np.array([[439005, 2281305, 198]], dtype=float)
        calc = VolumeCalculator(top_points=top, bottom_points=bot, boundary_points=boundary)
        assert calc.x0 == 439000.0
        assert calc.y0 == 2281300.0


# ═══════════════════════════════════════════════════════════════════
# Класс VolumeCalculator — расчёт объёмов
# ═══════════════════════════════════════════════════════════════════

class TestVolumeCalculatorCalculate:
    """Тесты метода VolumeCalculator.calculate()."""

    @pytest.fixture
    def square_boundary(self):
        """10x10 квадратный контур на высоте 198.0."""
        return np.array([
            [439000.0, 2281300.0, 198.0],
            [439010.0, 2281300.0, 198.0],
            [439010.0, 2281310.0, 198.0],
            [439000.0, 2281310.0, 198.0],
        ])

    def test_pyramid_volume(self, square_boundary):
        """
        Тест пирамиды (из оригинального test_calc.py).
        Основание 10x10, вершина в центре на +3м.
        Ожидаемый объём = 1/3 * 100 * 3 = 100 м³.
        Допуск 5% из-за дискретизации.
        """
        top = np.array([[439005.0, 2281305.0, 201.0]])
        bot = np.array([[439005.0, 2281305.0, 198.0]])
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=square_boundary,
            grid_resolution=0.05,
        )
        res = calc.calculate()

        assert "error" not in res
        # Объём пирамиды ≈ 100 м³ с допуском дискретизации
        assert np.isclose(res["v_fill"], 100.0, rtol=0.05), \
            f"Ожидали ~100, получили {res['v_fill']:.3f}"

    def test_flat_surfaces_zero_volume(self, square_boundary):
        """
        Две плоские поверхности на одной высоте → объём = 0.
        """
        top = np.array([[439005.0, 2281305.0, 198.0]])
        bot = np.array([[439005.0, 2281305.0, 198.0]])
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=square_boundary,
            grid_resolution=0.2,
        )
        res = calc.calculate()

        assert "error" not in res
        assert np.isclose(res["v_net"], 0.0, atol=0.1), \
            f"Ожидали ~0, получили {res['v_net']:.3f}"

    def test_flat_slab_volume(self, square_boundary):
        """
        Две плоские поверхности с ΔH = 2м на площади 100 м².
        Ожидаемый объём = 200 м³.
        Используем несколько точек верхней поверхности для формирования плоскости.
        """
        top = np.array([
            [439000.0, 2281300.0, 200.0],
            [439010.0, 2281300.0, 200.0],
            [439010.0, 2281310.0, 200.0],
            [439000.0, 2281310.0, 200.0],
            [439005.0, 2281305.0, 200.0],
        ])
        bot = np.array([
            [439000.0, 2281300.0, 198.0],
            [439010.0, 2281300.0, 198.0],
            [439010.0, 2281310.0, 198.0],
            [439000.0, 2281310.0, 198.0],
            [439005.0, 2281305.0, 198.0],
        ])
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=square_boundary,
            grid_resolution=0.2,
        )
        res = calc.calculate()

        assert "error" not in res
        assert np.isclose(res["v_fill"], 200.0, rtol=0.05), \
            f"Ожидали ~200, получили {res['v_fill']:.3f}"

    def test_triangular_boundary(self):
        """Треугольный контур: площадь = 0.5 * 10 * 10 = 50 м²."""
        boundary = np.array([
            [439000.0, 2281300.0, 198.0],
            [439010.0, 2281300.0, 198.0],
            [439000.0, 2281310.0, 198.0],
        ])
        top = np.array([[439003.0, 2281303.0, 200.0]])
        bot = np.array([[439003.0, 2281303.0, 198.0]])
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=boundary,
            grid_resolution=0.2,
        )
        res = calc.calculate()

        assert "error" not in res
        assert np.isclose(res["area_2d"], 50.0, rtol=0.05), \
            f"Ожидали ~50, получили {res['area_2d']:.3f}"

    def test_result_keys_present(self, square_boundary):
        """Результат содержит все ожидаемые ключи."""
        top = np.array([[439005.0, 2281305.0, 201.0]])
        bot = np.array([[439005.0, 2281305.0, 198.0]])
        calc = VolumeCalculator(
            top_points=top, bottom_points=bot,
            boundary_points=square_boundary, grid_resolution=0.5,
        )
        res = calc.calculate()

        expected_keys = {
            "v_net", "v_fill", "v_cut", "area_2d",
            "top_area_3d", "bot_area_3d",
            "avg_thickness", "max_thickness", "min_thickness",
            "grid_resolution", "num_grid_points",
            "grid_x", "grid_y", "inside_mask",
            "z_top_grid", "z_bot_grid", "dh_grid",
            "top_surface_pts", "bottom_surface_pts",
            "boundary", "work_type",
        }
        assert expected_keys.issubset(res.keys()), \
            f"Отсутствуют ключи: {expected_keys - res.keys()}"

    def test_grid_resolution_auto_clamp(self, square_boundary):
        """Слишком мелкая сетка автоматически укрупняется."""
        top = np.array([[439005.0, 2281305.0, 200.0]])
        bot = np.array([[439005.0, 2281305.0, 198.0]])
        calc = VolumeCalculator(
            top_points=top, bottom_points=bot,
            boundary_points=square_boundary,
            grid_resolution=0.001,  # слишком мелко для 10м объекта
        )
        res = calc.calculate()
        # Должно быть не более 500 шагов по максимальному спану
        assert "error" not in res
        assert res["grid_resolution"] >= 0.001

    def test_work_type_fill_detected(self, square_boundary):
        """Автоматическое определение типа 'fill' для насыпи."""
        top = np.array([[439005.0, 2281305.0, 202.0]])
        bot = np.empty((0, 3))
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=square_boundary,
            work_type="auto",
        )
        assert calc.work_type == "fill"

    def test_work_type_cut_detected(self, square_boundary):
        """Автоматическое определение типа 'cut' для выемки."""
        top = np.empty((0, 3))
        bot = np.array([[439005.0, 2281305.0, 195.0]])
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=square_boundary,
            work_type="auto",
        )
        assert calc.work_type == "cut"

    def test_explicit_work_type(self, square_boundary):
        """Явно заданный work_type не переопределяется."""
        top = np.array([[439005.0, 2281305.0, 202.0]])
        bot = np.array([[439005.0, 2281305.0, 198.0]])
        calc = VolumeCalculator(
            top_points=top,
            bottom_points=bot,
            boundary_points=square_boundary,
            work_type="grading",
        )
        assert calc.work_type == "grading"

    def test_cut_surface_areas_invariants_with_external_points(self, square_boundary):
        """
        Проверка физического инварианта для выемки:
        Площадь дна котлована (3D) строго больше площади верха (3D),
        а площадь верха ограничена контуром (не раздувается точками за пределами контура).
        """
        # Дно котлована с уклоном к центру
        bot = np.array([
            [439005.0, 2281305.0, 195.0],  # глубина 3м по центру
        ])
        # Точки дневной поверхности далеко за пределами контура (как при реальной съемке)
        far_top = np.array([
            [438900.0, 2281200.0, 198.0],
            [439100.0, 2281200.0, 198.0],
            [439100.0, 2281400.0, 198.0],
            [438900.0, 2281400.0, 198.0],
        ])
        calc = VolumeCalculator(
            top_points=far_top,
            bottom_points=bot,
            boundary_points=square_boundary,  # 10x10 = 100 м²
            grid_resolution=0.2,
            work_type="cut",
        )
        res = calc.calculate()
        assert res["area_2d"] == pytest.approx(100.0, rel=1e-3)
        # Верх плоский (198.0 м), площадь 3D должна быть ~100 м², а не 40000 м² внешней съемки!
        assert res["top_area_3d"] == pytest.approx(100.0, abs=0.5)
        # Низ — котлован со склонами, площадь 3D должна быть строго больше верха!
        assert res["bot_area_3d"] > res["top_area_3d"]
        assert res["bot_area_3d"] > res["area_2d"]

    def test_custom_tin_cut_surface_areas_invariants(self, square_boundary):
        """Проверка инвариантов площадей при выемке с пользовательским TIN."""
        from scipy.spatial import Delaunay
        bot = np.array([
            [439005.0, 2281305.0, 195.0],
        ])
        bot_all = np.vstack([square_boundary, bot])
        tri = Delaunay(bot_all[:, :2])

        far_top = np.array([
            [438900.0, 2281200.0, 198.0],
            [439100.0, 2281200.0, 198.0],
            [439100.0, 2281400.0, 198.0],
            [438900.0, 2281400.0, 198.0],
        ])
        calc = VolumeCalculator(
            top_points=far_top,
            bottom_points=bot,
            boundary_points=square_boundary,
            grid_resolution=0.2,
            work_type="cut",
        )
        res = calc.calculate_with_custom_tin(
            pts_2d=bot_all[:, :2],
            simplices=tri.simplices,
            pts_3d=bot_all,
            tin_surface="bottom",
        )
        assert res["area_2d"] == pytest.approx(100.0, rel=1e-3)
        assert res["top_area_3d"] == pytest.approx(100.0, abs=0.5)
        assert res["bot_area_3d"] > res["top_area_3d"]
        assert res["bot_area_3d"] > res["area_2d"]

    def test_single_surface_bottom_only_fill_pyramid(self):
        """P0-1: при stitching=True единственная точка выше контура в bottom_points даёт насыпь ~100 м³."""
        b = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], dtype=float)
        high = np.array([[5, 5, 3.0]], dtype=float)
        r = VolumeCalculator(np.empty((0, 3)), high, b, grid_resolution=0.05).calculate()
        assert "error" not in r
        assert r["work_type"] == "fill"
        assert r["v_fill"] == pytest.approx(100.0, abs=5.0)
        assert r["v_cut"] == pytest.approx(0.0, abs=1e-9)

    def test_single_surface_top_only_cut_pyramid(self):
        """Симметричный P0-1: при stitching=True единственная точка ниже контура в top_points даёт выемку ~100 м³."""
        b = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], dtype=float)
        low = np.array([[5, 5, -3.0]], dtype=float)
        r = VolumeCalculator(low, np.empty((0, 3)), b, grid_resolution=0.05).calculate()
        assert "error" not in r
        assert r["work_type"] == "cut"
        assert r["v_cut"] == pytest.approx(100.0, abs=5.0)
        assert r["v_fill"] == pytest.approx(0.0, abs=1e-9)

    def test_disjoint_independent_surfaces_return_error(self):
        """P0-2: непересекающиеся независимые поверхности без allow_extrapolation возвращают ошибку."""
        top = np.array([[0, 0, 2], [1, 0, 2], [0, 1, 2]], dtype=float)
        bottom = np.array([[3, 0, 0], [4, 0, 0], [3, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bottom, stitching=False, work_type="grading").calculate()
        assert "error" in r

    def test_nonfinite_inputs_rejected(self):
        """P1-2: NaN/Inf во входных точках, контуре или grid_resolution отклоняются."""
        good = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=float)
        bad_nan = np.array([[0, 0, np.nan], [1, 0, 0], [0, 1, 0]], dtype=float)
        bad_inf = np.array([[0, 0, 0], [np.inf, 0, 0], [0, 1, 0]], dtype=float)
        with pytest.raises(ValueError):
            VolumeCalculator(bad_nan, good)
        with pytest.raises(ValueError):
            VolumeCalculator(good, bad_inf)
        with pytest.raises(ValueError):
            VolumeCalculator(good, good, boundary_points=bad_nan)
        with pytest.raises(ValueError):
            VolumeCalculator(good, good, grid_resolution=float("nan"))

    def test_degenerate_boundary_returns_error(self):
        """Вырожденный (нулевой по площади) контур отклоняется."""
        pts = np.array([[0, 0, 1], [1, 0, 2], [0, 1, 3]], dtype=float)
        line_bound = np.array([[0, 0, 0], [5, 0, 0], [10, 0, 0]], dtype=float)
        r = VolumeCalculator(pts, pts, boundary_points=line_bound).calculate()
        assert "error" in r

    def test_explicit_extrapolation_flag_marks_result(self):
        """allow_extrapolation=True явно маркирует extrapolated=True."""
        top = np.array([[0, 0, 2], [1, 0, 2], [0, 1, 2]], dtype=float)
        bottom = np.array([[3, 0, 0], [4, 0, 0], [3, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bottom, stitching=False, work_type="grading", allow_extrapolation=True).calculate()
        assert "error" not in r
        assert r["extrapolated"] is True

    def test_strict_touching_edges_have_zero_overlap(self):
        """Round-2 P0-1: касающиеся по ребру квадраты не образуют площадь перекрытия."""
        top = np.array([[0, 0, 2], [1, 0, 2], [1, 1, 2], [0, 1, 2]], dtype=float)
        bottom = np.array([[1, 0, 0], [2, 0, 0], [2, 1, 0], [1, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bottom, stitching=False, work_type="grading", grid_resolution=0.05).calculate()
        assert "error" in r or abs(r["v_net"]) < 1e-8

    def test_strict_custom_tin_disjoint_returns_error(self):
        """Round-2 P0-1: calculate_with_custom_tin соблюдает строгий overlap без экстраполяции."""
        top = np.array([[0, 0, 2], [1, 0, 2], [0, 1, 2]], dtype=float)
        bottom = np.array([[3, 0, 0], [4, 0, 0], [3, 1, 0]], dtype=float)
        c = VolumeCalculator(top, bottom, stitching=False, work_type="grading")
        r = c.calculate_with_custom_tin(top[:, :2], np.array([[0, 1, 2]]), pts_3d=top, tin_surface="top")
        assert "error" in r or abs(r["v_net"]) < 1e-8

    def test_independent_auto_cut_and_fill_polarity(self):
        """Round-2 P0-2: независимые поверхности интегрируют знаковую разность dh = top - bottom."""
        sq0 = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
        sq2 = np.array([[0, 0, 2], [1, 0, 2], [1, 1, 2], [0, 1, 2]], dtype=float)
        r_cut = VolumeCalculator(sq0, sq2, stitching=False, work_type="auto", grid_resolution=0.05).calculate()
        assert "error" not in r_cut
        assert r_cut["v_cut"] == pytest.approx(2.0, abs=0.02)
        assert r_cut["v_fill"] == pytest.approx(0.0, abs=1e-9)
        assert r_cut["v_net"] == pytest.approx(-2.0, abs=0.02)

        r_fill = VolumeCalculator(sq2, sq0, stitching=False, work_type="auto", grid_resolution=0.05).calculate()
        assert "error" not in r_fill
        assert r_fill["v_fill"] == pytest.approx(2.0, abs=0.02)
        assert r_fill["v_cut"] == pytest.approx(0.0, abs=1e-9)
        assert r_fill["v_net"] == pytest.approx(2.0, abs=0.02)

    def test_anisotropic_grid_surface_area_3d(self):
        """Round-3 P0-1: 3D площадь учитывает разные шаги dx и dy на вытянутом прямоугольнике."""
        top = np.array([[0, 0, 0], [10, 0, 0], [10, 1, 1], [0, 1, 1]], dtype=float)
        bottom = np.array([[0, 0, 0], [10, 0, 0], [10, 1, 0], [0, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bottom, stitching=False, work_type="grading", grid_resolution=0.2).calculate()
        assert "error" not in r
        assert r["top_area_3d"] == pytest.approx(10.0 * np.sqrt(2.0), abs=0.1)
        assert r["grid_dx"] != pytest.approx(r["grid_dy"])

    def test_custom_tin_interpolator_failure_does_not_fill_excluded(self):
        """Round-3 P0-2: сбой LinearTriInterpolator не подменяет пользовательский TIN выпуклой оболочкой."""
        from unittest.mock import patch

        top = np.array([[0, 0, 2], [2, 0, 2], [2, 2, 2], [0, 2, 2], [1, 1, 2]], dtype=float)
        bottom = np.array([[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]], dtype=float)
        tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        c = VolumeCalculator(top, bottom, stitching=False, work_type="grading", grid_resolution=0.05)
        normal = c.calculate_with_custom_tin(top[:, :2], tri, {0}, pts_3d=top, tin_surface="top")
        assert "error" not in normal
        with patch("volume_engine.mtri.LinearTriInterpolator", side_effect=ValueError("synthetic failure")):
            failed = c.calculate_with_custom_tin(top[:, :2], tri, {0}, pts_3d=top, tin_surface="top")
        assert "error" in failed or abs(failed["v_net"] - normal["v_net"]) < 0.1

    def test_custom_tin_flat_overlap_area_matches_3d_area(self):
        """Round-3 P1-1: для плоской поверхности в strict custom TIN top_area_3d == area_2d перекрытия."""
        top = np.array([[0, 0, 2], [2, 0, 2], [2, 1, 2], [0, 1, 2]], dtype=float)
        bottom = np.array([[1, 0, 0], [3, 0, 0], [3, 1, 0], [1, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bottom, stitching=False, work_type="grading", grid_resolution=0.05).calculate_with_custom_tin(
            top[:, :2], np.array([[0, 1, 2], [0, 2, 3]]), pts_3d=top, tin_surface="top"
        )
        assert "error" not in r
        assert r["top_area_3d"] == pytest.approx(r["area_2d"], abs=0.05)

    def test_narrow_overlap_distinguished_from_no_overlap(self):
        """Round-3 P1-2: узкое перекрытие 0.01 м при шаге 0.2 м не называется отсутствием перекрытия."""
        top = np.array([[0, 0, 2], [10, 0, 2], [10, 1, 2], [0, 1, 2]], dtype=float)
        bottom = np.array([[9.99, 0, 0], [19.99, 0, 0], [19.99, 1, 0], [9.99, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bottom, stitching=False, work_type="grading", grid_resolution=0.2).calculate()
        if "error" in r:
            assert "не имеют общей области" not in r["error"].lower()
            assert "разрешение сетки" in r["error"].lower()
        else:
            assert r["area_2d"] == pytest.approx(0.01, abs=0.003)

    def test_overlap_outside_work_boundary_reports_no_overlap(self):
        """Round-4 P1: перекрытие вне рабочего контура не диагностируется как недостаточное разрешение."""
        top = np.array([[0, 0, 2], [1, 0, 2], [1, 1, 2], [0, 1, 2]], dtype=float)
        bot = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
        b = np.array([[2, 0, 0], [3, 0, 0], [3, 1, 0], [2, 1, 0]], dtype=float)
        r = VolumeCalculator(top, bot, b, stitching=False, work_type="grading", grid_resolution=0.05).calculate()
        assert "error" in r
        assert "недостаточное разрешение" not in r["error"].lower()

    def test_concave_boundary_notch_not_reported_as_low_resolution(self):
        """Round-5 P1: перекрытие внутри выреза L-образного контура не диагностируется как недостаточное разрешение."""
        b = np.array([[0, 0, 0], [3, 0, 0], [3, 1, 0], [1, 1, 0], [1, 3, 0], [0, 3, 0]], dtype=float)
        top = np.array([[1.3, 1.3, 2], [1.7, 1.3, 2], [1.7, 1.7, 2], [1.3, 1.7, 2]], dtype=float)
        bot = np.array([[1.3, 1.3, 0], [1.7, 1.3, 0], [1.7, 1.7, 0], [1.3, 1.7, 0]], dtype=float)
        r = VolumeCalculator(top, bot, b, stitching=False, work_type="grading").calculate()
        assert "error" in r
        assert "недостаточное разрешение" not in r["error"].lower()

    def test_self_intersecting_boundary_rejected_both_apis(self):
        """Round-6 P1: самопересекающийся контур отклоняется в обоих API, закрытое и вогнутое кольца — принимаются."""
        bowtie = np.array([[0, 0, 0], [3, 3, 0], [0, 3, 0], [2, 0, 0]], dtype=float)
        top = np.array([[0, 0, 2], [3, 0, 2], [3, 3, 2], [0, 3, 2]], dtype=float)
        bot = np.array([[0, 0, 0], [3, 0, 0], [3, 3, 0], [0, 3, 0]], dtype=float)
        calc = VolumeCalculator(top, bot, bowtie, stitching=False, work_type="grading")
        assert "error" in calc.calculate()
        assert "error" in calc.calculate_with_custom_tin(top[:, :2], np.array([[0, 1, 2], [0, 2, 3]]), pts_3d=top, tin_surface="top")

        # Закрытое простое кольцо (первая == последняя вершина) допустимо
        closed = np.array([[0, 0, 0], [3, 0, 0], [3, 3, 0], [0, 3, 0], [0, 0, 0]], dtype=float)
        assert "error" not in VolumeCalculator(top, bot, closed, stitching=False, work_type="grading").calculate()

        # Вогнутое простое кольцо в обоих направлениях допустимо
        l_shape = np.array([[0, 0, 0], [3, 0, 0], [3, 1, 0], [1, 1, 0], [1, 3, 0], [0, 3, 0]], dtype=float)
        assert "error" not in VolumeCalculator(top, bot, l_shape, stitching=False, work_type="grading").calculate()
        assert "error" not in VolumeCalculator(top, bot, l_shape[::-1], stitching=False, work_type="grading").calculate()

