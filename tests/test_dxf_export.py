# -*- coding: utf-8 -*-
import os
import tempfile
import pytest
import numpy as np
import ezdxf

from geo_parser import GeoPoint
from volume_engine import VolumeCalculator
from dxf_exporter import export_cartogram_dxf, choose_auto_grid_step, DEFAULT_DXF_LAYERS


def test_choose_auto_grid_step():
    assert choose_auto_grid_step(10.0, 20.0) == 2.0
    assert choose_auto_grid_step(50.0, 40.0) == 5.0
    assert choose_auto_grid_step(120.0, 80.0) == 10.0
    assert choose_auto_grid_step(250.0, 200.0) == 20.0
    assert choose_auto_grid_step(500.0, 500.0) == 50.0


def test_dxf_export_basic():
    # 20x20m flat slab with 1.5m thickness
    top_pts = np.array([
        [0.0, 0.0, 101.5],
        [20.0, 0.0, 101.5],
        [20.0, 20.0, 101.5],
        [0.0, 20.0, 101.5],
        [10.0, 10.0, 101.5]
    ])
    bot_pts = np.array([
        [0.0, 0.0, 100.0],
        [20.0, 0.0, 100.0],
        [20.0, 20.0, 100.0],
        [0.0, 20.0, 100.0],
        [10.0, 10.0, 100.0]
    ])
    boundary = np.array([
        [0.0, 0.0, 100.0],
        [20.0, 0.0, 100.0],
        [20.0, 20.0, 100.0],
        [0.0, 20.0, 100.0]
    ])

    calc = VolumeCalculator(top_pts, bot_pts, boundary_points=boundary, grid_resolution=0.5, work_type="grading")
    res = calc.calculate()
    assert "error" not in res

    geo_points = [
        GeoPoint(id="T1", x=0.0, y=0.0, h=101.5, surface_type="top"),
        GeoPoint(id="T2", x=20.0, y=20.0, h=101.5, surface_type="top"),
        GeoPoint(id="B1", x=0.0, y=0.0, h=100.0, surface_type="bottom"),
        GeoPoint(id="B2", x=20.0, y=20.0, h=100.0, surface_type="bottom"),
    ]

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
        out_path = tf.name

    try:
        ok, msg = export_cartogram_dxf(
            calc_results=res,
            points=geo_points,
            boundary_indices=[0, 1, 2, 3],
            output_path=out_path,
            grid_step=5.0,
            text_height=0.4,
            include_grid=True,
            include_node_elevations=True,
            include_cell_volumes=True,
            include_zero_line=True,
            include_boundary=True,
            include_survey_points=True,
            include_balance_table=True,
        )
        assert ok is True
        assert os.path.exists(out_path)
        assert os.path.getsize(out_path) > 1000

        # Читаем через ezdxf и проверяем структуру
        doc = ezdxf.readfile(out_path)
        assert doc.dxfversion == "AC1024"  # R2010

        # Проверяем слои
        layer_names = set(layer.dxf.name for layer in doc.layers)
        for expected in ["0_ГРАНИЦА_РАБОТ", "0_СЕТКА_КАРТОГРАММЫ", "ОТМЕТКИ_КРАСНЫЕ", "ОТМЕТКИ_ЧЕРНЫЕ", "РЕЗУЛЬТАТЫ_РАСЧЕТА"]:
            assert expected in layer_names

        # Проверяем элементы в пространстве модели
        msp = doc.modelspace()
        texts = list(msp.query("TEXT"))
        assert len(texts) > 0

        # Проверяем наличие кириллических надписей
        text_contents = [t.dxf.text for t in texts]
        assert any("РЕЗУЛЬТАТЫ РАСЧЕТА ОБЪЕМА" in t for t in text_contents)
        assert any("м3" in t for t in text_contents)
        assert any("м2" in t for t in text_contents)

        # Проверяем полилинию границы
        polylines = list(msp.query("LWPOLYLINE"))
        assert len(polylines) >= 1

    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_dxf_export_zero_line_detection():
    # Наклонные поверхности с линией нулевых работ (пересечение)
    top_pts = np.array([
        [0.0, 0.0, 102.0],
        [20.0, 0.0, 98.0],
        [20.0, 20.0, 98.0],
        [0.0, 20.0, 102.0],
    ])
    bot_pts = np.array([
        [0.0, 0.0, 100.0],
        [20.0, 0.0, 100.0],
        [20.0, 20.0, 100.0],
        [0.0, 20.0, 100.0],
    ])
    boundary = np.array([
        [0.0, 0.0, 100.0],
        [20.0, 0.0, 100.0],
        [20.0, 20.0, 100.0],
        [0.0, 20.0, 100.0]
    ])

    calc = VolumeCalculator(top_pts, bot_pts, boundary_points=boundary, grid_resolution=0.5, work_type="grading")
    res = calc.calculate()
    assert res["v_fill"] > 0
    assert res["v_cut"] > 0

    with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
        out_path = tf.name

    try:
        ok, msg = export_cartogram_dxf(
            calc_results=res,
            points=[],
            boundary_indices=[0, 1, 2, 3],
            output_path=out_path,
            grid_step=5.0,
            include_zero_line=True,
        )
        assert ok is True
        doc = ezdxf.readfile(out_path)
        msp = doc.modelspace()
        zero_lines = [line for line in msp.query("LINE") if line.dxf.layer == "0_НУЛЕВАЯ_ЛИНИЯ"]
        assert len(zero_lines) > 0
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_dxf_export_graceful_failures():
    ok, msg = export_cartogram_dxf({}, [], [], "test.dxf")
    assert ok is False
    assert "Отсутствуют результаты" in msg


def test_dxf_export_all_tabs():
    from dxf_exporter import (
        export_surface_3d_dxf,
        export_tin_dxf,
        export_contours_dxf,
        export_diff_dxf,
        export_plan_2d_dxf,
    )

    top_pts = np.array([
        [0.0, 0.0, 105.0],
        [20.0, 0.0, 105.0],
        [20.0, 20.0, 105.0],
        [0.0, 20.0, 105.0],
        [10.0, 10.0, 106.0]
    ])
    bot_pts = np.array([
        [0.0, 0.0, 100.0],
        [20.0, 0.0, 100.0],
        [20.0, 20.0, 100.0],
        [0.0, 20.0, 100.0],
        [10.0, 10.0, 100.0]
    ])
    boundary = np.array([
        [0.0, 0.0, 100.0],
        [20.0, 0.0, 100.0],
        [20.0, 20.0, 100.0],
        [0.0, 20.0, 100.0]
    ])

    calc = VolumeCalculator(top_pts, bot_pts, boundary_points=boundary, grid_resolution=0.5, work_type="cut")
    res = calc.calculate()
    geo_pts = [
        GeoPoint(id="P1", x=0.0, y=0.0, h=100.0, surface_type="bottom"),
        GeoPoint(id="P2", x=20.0, y=0.0, h=100.0, surface_type="bottom"),
        GeoPoint(id="P3", x=20.0, y=20.0, h=100.0, surface_type="bottom"),
        GeoPoint(id="P4", x=0.0, y=20.0, h=100.0, surface_type="bottom"),
        GeoPoint(id="P5", x=10.0, y=10.0, h=100.0, surface_type="bottom"),
    ]

    with tempfile.TemporaryDirectory() as td:
        # 1. 2D Plan
        p_plan = os.path.join(td, "plan.dxf")
        ok, msg = export_plan_2d_dxf(res, geo_pts, [0, 1, 2, 3], p_plan)
        assert ok is True
        doc = ezdxf.readfile(p_plan)
        assert len(list(doc.modelspace().query("POINT"))) > 0

        # 2. 3D Model
        p_3d = os.path.join(td, "3d.dxf")
        ok, msg = export_surface_3d_dxf(res, geo_pts, [0, 1, 2, 3], p_3d)
        assert ok is True
        doc = ezdxf.readfile(p_3d)
        assert len(list(doc.modelspace().query("3DFACE"))) > 0

        # 3. TIN
        p_tin = os.path.join(td, "tin.dxf")
        ok, msg = export_tin_dxf(res, geo_pts, [0, 1, 2, 3], None, p_tin)
        assert ok is True
        doc = ezdxf.readfile(p_tin)
        assert len(list(doc.modelspace().query("3DFACE"))) > 0
        assert len(list(doc.modelspace().query("LINE"))) > 0

        # 4. Contours
        p_cnt = os.path.join(td, "contours.dxf")
        ok, msg = export_contours_dxf(res, geo_pts, [0, 1, 2, 3], p_cnt, contour_step=0.5)
        assert ok is True
        doc = ezdxf.readfile(p_cnt)
        assert len(list(doc.modelspace().query("LWPOLYLINE"))) > 0

        # 5. Diff
        p_diff = os.path.join(td, "diff.dxf")
        ok, msg = export_diff_dxf(res, geo_pts, [0, 1, 2, 3], p_diff)
        assert ok is True
        doc = ezdxf.readfile(p_diff)
        assert len(list(doc.modelspace().query("TEXT"))) > 0


def test_auto_save_all_tabs_to_project(tmp_path):
    """Проверяет, что сохранение PNG, DXF и отчета выполняется автоматически в папку проекта с коротким сообщением."""
    from unittest.mock import MagicMock
    import tkinter.messagebox
    from interactive_app import VolumeApp

    # Создаем mock app
    app = VolumeApp.__new__(VolumeApp)
    app.tk = MagicMock()
    app._current_project_dir = str(tmp_path)
    app.points = [
        GeoPoint(id="1", x=0.0, y=0.0, h=10.0, surface_type="top"),
        GeoPoint(id="2", x=10.0, y=0.0, h=10.0, surface_type="top"),
        GeoPoint(id="3", x=10.0, y=10.0, h=10.0, surface_type="top"),
        GeoPoint(id="4", x=0.0, y=10.0, h=10.0, surface_type="top"),
    ]
    app.boundary_indices = [0, 1, 2, 3]
    app.calc_results = {
        "v_fill": 100.0,
        "v_cut": 0.0,
        "v_net": 100.0,
        "area_2d": 100.0,
        "top_area_3d": 100.0,
        "bot_area_3d": 100.0,
        "avg_thickness": 1.0,
        "max_thickness": 1.0,
        "min_thickness": 1.0,
        "boundary": np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]]),
        "work_type": "fill",
        "top_surface_pts": np.array([[0.0, 0.0, 10.0], [10.0, 0.0, 10.0], [10.0, 10.0, 10.0]]),
    }
    app.tin_simplices = None
    app.contour_step = 0.5
    app.lbl_report_status = MagicMock()
    app.txt_results = MagicMock()
    app.txt_results.get.return_value = "Тестовый отчет"

    app.TAB_2D = "2D План / Сечения"
    app.TAB_3D = "3D Поверхность"
    app.TAB_DIFF = "Картограмма масс"
    app.TAB_TIN = "TIN Триангуляция"
    app.TAB_CONTOURS = "Горизонтали"
    app.TAB_TABLE = "Таблица точек"

    # 1. Проверка _clean_tab_name_for_file
    assert app._clean_tab_name_for_file(app.TAB_2D) == "2D_План"
    assert app._clean_tab_name_for_file(app.TAB_3D) == "3D_Модель"
    assert app._clean_tab_name_for_file(app.TAB_DIFF) == "Картограмма"
    assert app._clean_tab_name_for_file(app.TAB_TIN) == "TIN_Триангуляция"
    assert app._clean_tab_name_for_file(app.TAB_CONTOURS) == "Горизонтали"

    shown_messages = []
    def mock_showinfo(title, msg, **kwargs):
        shown_messages.append((title, msg))

    orig_showinfo = tkinter.messagebox.showinfo
    orig_showerror = tkinter.messagebox.showerror
    tkinter.messagebox.showinfo = mock_showinfo
    tkinter.messagebox.showerror = MagicMock()
    try:
        # 2. Экспорт DXF для всех графических вкладок
        tabs = [app.TAB_2D, app.TAB_3D, app.TAB_DIFF, app.TAB_TIN, app.TAB_CONTOURS]
        for tab in tabs:
            shown_messages.clear()
            app._export_tab_dxf(tab)
            assert len(shown_messages) == 1, f"Failed for tab {tab}"
            title, msg = shown_messages[0]
            assert title == "Сохранено"
            assert "сохранен в папку проекта." in msg
            assert ".dxf" in msg

        # 3. Сохранение отчета
        shown_messages.clear()
        app._save_report_to_project()
        assert len(shown_messages) == 1
        title, msg = shown_messages[0]
        assert title == "Сохранено"
        assert "сохранен в папку проекта." in msg
        assert "_report.txt" in msg

    finally:
        tkinter.messagebox.showinfo = orig_showinfo
        tkinter.messagebox.showerror = orig_showerror


def test_dxf_cell_volumes_match_total_anisotropic_grid(tmp_path):
    """Round-3 P0-1: сумма объёмов ячеек в DXF совпадает с общим объёмом при dx != dy."""
    top = np.array([[0, 0, 2], [10, 0, 2], [10, 1, 2], [0, 1, 2]], dtype=float)
    bottom = np.array([[0, 0, 0], [10, 0, 0], [10, 1, 0], [0, 1, 0]], dtype=float)
    res = VolumeCalculator(top, bottom, stitching=False, work_type="grading", grid_resolution=0.2).calculate()
    assert "error" not in res
    out_dxf = tmp_path / "anisotropic.dxf"
    ok, msg = export_cartogram_dxf(
        res, [], [], str(out_dxf),
        grid_step=1.0,
        include_survey_points=False,
        include_node_elevations=False,
        include_zero_line=False,
    )
    assert ok, msg
    doc = ezdxf.readfile(str(out_dxf))
    vals = [float(e.dxf.text.split()[0]) for e in doc.modelspace().query("TEXT") if e.dxf.layer == "ОБЪЕМЫ_ЯЧЕЕК"]
    assert sum(vals) == pytest.approx(res["v_net"], abs=0.6)


def test_dxf_stitched_cut_signed_cell_total(tmp_path):
    """Round-4 P0-1: в сшитом режиме выемки подписи ячеек имеют отрицательный знак и сходятся с v_net."""
    b = np.array([[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0]], dtype=float)
    res = VolumeCalculator(np.empty((0, 3)), np.array([[5, 5, -3.0]]), b, work_type="cut", grid_resolution=0.05).calculate()
    assert res["v_net"] < -90
    out_dxf = tmp_path / "cut.dxf"
    ok, msg = export_cartogram_dxf(
        res, [], [], str(out_dxf),
        grid_step=2.0, coord_swap=False, text_height=0.2,
        include_survey_points=False, include_node_elevations=False, include_zero_line=False,
    )
    assert ok, msg
    doc = ezdxf.readfile(str(out_dxf))
    vals = [float(e.dxf.text.split()[0]) for e in doc.modelspace().query("TEXT") if e.dxf.layer == "ОБЪЕМЫ_ЯЧЕЕК"]
    assert sum(vals) == pytest.approx(res["v_net"], abs=2.0)


def test_dxf_strict_cartogram_no_unsupported_node_labels(tmp_path):
    """Round-4 P0-2: в строгом режиме без экстраполяции DXF не рисует узловые отметки вне перекрытия."""
    top = np.array([[0, 0, 2], [2, 0, 2], [2, 1, 2], [0, 1, 2]], dtype=float)
    bot = np.array([[1, 0, 0], [3, 0, 0], [3, 1, 0], [1, 1, 0]], dtype=float)
    res = VolumeCalculator(top, bot, stitching=False, work_type="grading", grid_resolution=0.05).calculate()
    assert res["extrapolated"] is False
    out_dxf = tmp_path / "strict.dxf"
    ok, msg = export_cartogram_dxf(
        res, [], [], str(out_dxf),
        grid_step=0.5, coord_swap=False, text_height=0.2,
        include_survey_points=False, include_cell_volumes=False, include_zero_line=False,
    )
    assert ok, msg
    doc = ezdxf.readfile(str(out_dxf))
    labels = [
        e for e in doc.modelspace().query("TEXT")
        if e.dxf.layer in ("ОТМЕТКИ_РАБОЧИЕ_НАСЫПЬ", "ОТМЕТКИ_РАБОЧИЕ_ВЫЕМКА")
    ]
    unsupported = [e for e in labels if e.dxf.insert.x < 0.8 or e.dxf.insert.x > 2.3]
    assert unsupported == []


def test_dxf_coarse_cartogram_cell_conserves_volume(tmp_path):
    """Round-5 P0-1: при грубом шаге картограммы (10 м на 1x1 м) объём ячейки не теряется."""
    top = np.array([[0, 0, 2], [1, 0, 2], [1, 1, 2], [0, 1, 2]], dtype=float)
    bot = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], dtype=float)
    res = VolumeCalculator(top, bot, stitching=False, work_type="grading").calculate()
    out_dxf = tmp_path / "coarse.dxf"
    ok, msg = export_cartogram_dxf(
        res, [], [], str(out_dxf),
        grid_step=10.0, coord_swap=False, text_height=0.2,
        include_survey_points=False, include_node_elevations=False, include_zero_line=False,
    )
    assert ok, msg
    doc = ezdxf.readfile(str(out_dxf))
    vals = [float(e.dxf.text.split()[0]) for e in doc.modelspace().query("TEXT") if e.dxf.layer == "ОБЪЕМЫ_ЯЧЕЕК"]
    assert sum(vals) == pytest.approx(res["v_net"], abs=0.11)


def test_dxf_stitched_custom_tin_excluded_node_not_fabricated(tmp_path):
    """Round-5 P0-2: в stitched custom TIN исключённый треугольник не получает вымышленную узловую отметку."""
    top = np.array([[0, 0, 2], [2, 0, 2], [2, 2, 2], [0, 2, 2], [1, 1, 2]], dtype=float)
    bot = np.array([[0, 0, 0], [2, 0, 0], [2, 2, 0], [0, 2, 0]], dtype=float)
    tri = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
    res = VolumeCalculator(top, bot, bot, stitching=True, work_type="fill", grid_resolution=0.05).calculate_with_custom_tin(
        top[:, :2], tri, {0}, pts_3d=top, tin_surface="top"
    )
    assert "error" not in res
    out_dxf = tmp_path / "excluded.dxf"
    ok, msg = export_cartogram_dxf(
        res, [], [], str(out_dxf),
        grid_step=0.5, coord_swap=False, text_height=0.2,
        include_survey_points=False, include_cell_volumes=False, include_zero_line=False,
    )
    assert ok, msg
    doc = ezdxf.readfile(str(out_dxf))
    bad = [
        e.dxf.text for e in doc.modelspace().query("TEXT")
        if e.dxf.layer == "ОТМЕТКИ_РАБОЧИЕ_НАСЫПЬ"
        and abs(e.dxf.insert.x - 1.05) < 0.01
        and abs(e.dxf.insert.y - 0.1) < 0.01
    ]
    assert bad == []


def test_dxf_atomic_save_failure_preserves_existing(tmp_path):
    """P0-02: при ошибке сохранения DXF существующий файл остаётся нетронутым, временных файлов нет."""
    from unittest.mock import patch
    from dxf_exporter import _atomic_save_dxf
    import ezdxf

    out = tmp_path / "existing.dxf"
    out.write_bytes(b"OLD_DXF_CONTENT")
    doc = ezdxf.new("R2010")

    with patch.object(doc, "saveas", side_effect=OSError("synthetic dxf write failure")):
        with pytest.raises(OSError):
            _atomic_save_dxf(doc, str(out))

    assert out.read_bytes() == b"OLD_DXF_CONTENT"
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".dxf_tmp_")] == []
