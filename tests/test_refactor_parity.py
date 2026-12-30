# -*- coding: utf-8 -*-
"""
Regression and parity tests for surgical refactoring:
- surface_classification.py (headless two-surface detection & classification)
- active_simplices_for_export() in dxf_exporter.py
- VolumeApp classification, TIN->DXF export, empty-project save, atomic report, _on_closing
- Core module byte-for-byte sync between v1/ and v2/
"""
import math
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import ezdxf
import numpy as np
import pytest

from dxf_exporter import active_simplices_for_export, export_tin_dxf
from geo_parser import GeoPoint
from project_storage import ProjectStorageService
from surface_classification import (
    classify_surface_pairs_and_planes,
    detect_two_surfaces_heuristic,
    resolve_two_surface_labels,
)


def _make_sloping_slab_points():
    pts = []
    for x, y in [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]:
        for offset in (0.0, 0.2):
            pts.append(GeoPoint(str(len(pts)), x, y, x / 10.0 + offset))
    return pts


def _make_probe_app():
    import interactive_app as app_mod

    method_names = [
        "_auto_classify_initial",
        "_auto_split_by_height",
        "_detect_two_surfaces_heuristic",
        "_adjust_work_zone_boundary_for_two_surfaces",
        "_invalidate_boundary_cache",
        "_invalidate_calc_results",
        "_detect_work_type_from_points",
        "_get_split_height",
        "_get_point_surface",
        "_is_two_surfaces",
        "calculate_volume",
        "_export_tab_dxf",
        "_strip_date_from_folder_name",
        "_clean_tab_name_for_file",
        "save_project_state",
        "_get_project_file_path",
        "_auto_save_report",
        "_on_closing",
    ]
    attrs = {name: app_mod.VolumeApp.__dict__[name] for name in method_names}
    probe_cls = type("ProbeVolumeApp", (), attrs)
    app = probe_cls()
    app.ent_res = SimpleNamespace(get=lambda: "0.2")
    app._current_file_path = None
    app._current_project_dir = None
    app._current_project_file_path = None
    app._column_mapping = None
    app._tin_simplices = None
    app._tin_custom_simplices = None
    app._tin_excluded = set()
    app._tin_excluded_by_surface = {}
    app._undo_stack = []
    app._is_separate_surfaces = False
    app._auto_save_dirty = False
    app._auto_save_timer = None
    app._boundary_calc_timer = None
    app._labels_update_timer = None
    app._pan_draw_timers = {}
    app.boundary_indices = []
    app.calc_results = None
    app.TAB_2D = "2D"
    app.TAB_3D = "3D"
    app.TAB_DIFF = "DIFF"
    app.TAB_TIN = "TIN"
    app.TAB_CONTOURS = "Горизонтали"
    app._redraw_tin = lambda *a, **kw: None
    app._display_results = lambda *a, **kw: None
    app.txt_results = SimpleNamespace(get=lambda *a, **kw: "REPORT\n")
    app.lbl_report_status = SimpleNamespace(configure=lambda **kw: None)
    app._update_all_views = lambda *a, **kw: None
    app._schedule_auto_save = lambda *a, **kw: None
    app._update_toolbar_volume_labels = lambda *a, **kw: None
    app.points = _make_sloping_slab_points()
    return app, app_mod


# ==================== 1. surface_classification unit tests ====================

def test_detect_two_surfaces_sloping_slab_and_nonfinite_guard():
    pts = _make_sloping_slab_points()
    assert detect_two_surfaces_heuristic(pts) is True

    # Non-finite coordinate must fail-safe to False
    bad = list(pts) + [GeoPoint("bad", 5.0, 5.0, float("nan"))]
    assert detect_two_surfaces_heuristic(bad) is False
    assert classify_surface_pairs_and_planes(bad) is None


def test_classify_sloping_slab_with_unpaired_points():
    pts = _make_sloping_slab_points()
    # Add two unpaired points in the middle of the sloping slab (top & bottom planes)
    pts.append(GeoPoint("mid_bot", 5.0, 5.0, 0.5 + 0.01))
    pts.append(GeoPoint("mid_top", 2.0, 8.0, 0.2 + 0.19))

    labels = classify_surface_pairs_and_planes(pts)
    assert labels is not None
    assert labels[:8] == ["bottom", "top"] * 4
    assert labels[8] == "bottom"
    assert labels[9] == "top"


def test_resolve_two_surface_labels_preserves_explicit_without_pairs():
    pts = [
        GeoPoint("b1", 0.0, 0.0, 10.0, surface_type="bottom"),
        GeoPoint("b2", 10.0, 0.0, 10.0, surface_type="bottom"),
        GeoPoint("b3", 0.0, 10.0, 10.0, surface_type="bottom"),
        GeoPoint("t1", 3.0, 3.0, 10.5, surface_type="top"),
        GeoPoint("t2", 7.0, 3.0, 10.5, surface_type="top"),
        GeoPoint("t3", 3.0, 7.0, 10.5, surface_type="top"),
    ]
    labels, preserved = resolve_two_surface_labels(pts, preserve_explicit=True)
    assert labels is None
    assert preserved is True

    labels_no_preserve, preserved2 = resolve_two_surface_labels(pts, preserve_explicit=False)
    assert preserved2 is False
    assert labels_no_preserve == ["bottom", "bottom", "bottom", "top", "top", "top"]


# ==================== 2. active_simplices_for_export tests ====================

def test_active_simplices_for_export_three_states():
    assert active_simplices_for_export(None, {0}) is None

    empty = active_simplices_for_export([], set())
    assert isinstance(empty, np.ndarray) and empty.shape == (0, 3)

    simps = np.array([[0, 1, 2], [1, 2, 3]])
    filtered = active_simplices_for_export(simps, {1})
    assert filtered.shape == (1, 3)
    assert filtered[0].tolist() == [0, 1, 2]

    all_excl = active_simplices_for_export(simps, {0, 1})
    assert isinstance(all_excl, np.ndarray) and all_excl.shape == (0, 3)

    # P2-02: numpy array containing single index 0 must not be treated as falsy
    np_zero = active_simplices_for_export(simps, np.array([0]))
    assert np_zero.shape == (1, 3)
    assert np_zero[0].tolist() == [1, 2, 3]


def test_paired_line_z_shift_invariance_and_4cm_float_boundary():
    # P1-05: 3 vertical pairs on Y=0 + 4 unpaired points on Y=10 must be invariant to Z shift
    results = []
    for z0 in (-100.0, 0.0, 100.0):
        pts = [
            GeoPoint("p0b", 0.0, 0.0, z0),
            GeoPoint("p0t", 0.0, 0.0, z0 + 0.2),
            GeoPoint("p1b", 5.0, 0.0, z0),
            GeoPoint("p1t", 5.0, 0.0, z0 + 0.2),
            GeoPoint("p2b", 10.0, 0.0, z0),
            GeoPoint("p2t", 10.0, 0.0, z0 + 0.2),
            GeoPoint("u0", 0.0, 10.0, z0),
            GeoPoint("u1", 10.0, 10.0, z0),
            GeoPoint("u2", 2.0, 10.0, z0 + 0.2),
            GeoPoint("u3", 8.0, 10.0, z0 + 0.2),
        ]
        labels = classify_surface_pairs_and_planes(pts)
        assert labels is not None
        results.append(labels)
    assert results[0] == results[1] == results[2]

    # P2-01: 4cm slab must be detected identically at Z=0, Z=10, and Z=200
    for z0 in (0.0, 10.0, 200.0):
        slab_4cm = []
        for x, y in [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]:
            slab_4cm.append(GeoPoint(f"b_{x}_{y}", x, y, z0))
            slab_4cm.append(GeoPoint(f"t_{x}_{y}", x, y, z0 + 0.04))
        assert detect_two_surfaces_heuristic(slab_4cm) is True
        assert classify_surface_pairs_and_planes(slab_4cm) == ["bottom", "top"] * 4


def test_export_tin_dxf_rejects_all_excluded_simplices(tmp_path):
    pts = [
        GeoPoint("1", 0, 0, 0),
        GeoPoint("2", 10, 0, 0),
        GeoPoint("3", 10, 10, 0),
    ]
    simps = active_simplices_for_export(np.array([[0, 1, 2]]), {0})
    out = str(tmp_path / "empty_tin.dxf")
    ok, msg = export_tin_dxf({}, pts, [0, 1, 2], simps, out, coord_swap=True)
    assert ok is False
    assert not Path(out).exists()


# ==================== 3. VolumeApp parity & regression tests ====================

def test_sloping_slab_both_classification_paths_give_20_m3():
    app, _ = _make_probe_app()
    app._auto_classify_initial()
    assert app.calculate_volume() is True
    assert math.isclose(app.calc_results["v_net"], 20.0, rel_tol=1e-4)

    # Repeated Auto-Z must be strictly idempotent (keep undo stack & tin_excluded)
    app._undo_stack.append(("sentinel",))
    app._tin_excluded.add(0)
    app._auto_split_by_height()
    assert app._undo_stack == [("sentinel",)]
    assert app._tin_excluded == {0}
    assert app.calculate_volume() is True
    assert math.isclose(app.calc_results["v_net"], 20.0, rel_tol=1e-4)


def test_tin_dxf_export_respects_excluded_triangles(tmp_path):
    app, app_mod = _make_probe_app()
    app._is_separate_surfaces = True
    for i, pt in enumerate(app.points):
        pt.surface_type = "top" if i % 2 else "bottom"
    app.boundary_indices = [0, 2, 4, 6]
    app._current_project_dir = str(tmp_path)
    assert app.calculate_volume() is True
    assert app.calc_results.get("active_simplices") is None

    app._tin_simplices = np.array([[1, 3, 5], [1, 5, 7]])
    app._tin_excluded = {1}
    with patch.object(app_mod.messagebox, "showinfo", lambda *a, **kw: None), \
         patch.object(app_mod.messagebox, "showerror", lambda *a, **kw: None):
        app._export_tab_dxf("TIN")

    dxf_files = list(tmp_path.glob("*.dxf"))
    assert len(dxf_files) == 1
    doc = ezdxf.readfile(str(dxf_files[0]))
    assert len(doc.modelspace().query("3DFACE")) == 1


def test_save_project_state_allows_clearing_existing_project(tmp_path):
    app, _ = _make_probe_app()
    app._current_project_dir = str(tmp_path)
    source = str(tmp_path / "survey.txt")
    assert app.save_project_state(source) is True

    app.points.clear()
    app._auto_save_dirty = True
    assert app.save_project_state(source) is True
    assert app._auto_save_dirty is False

    saved = ProjectStorageService.load_project_file(app._get_project_file_path(source))
    assert saved is not None
    assert len(saved["points"]) == 0

    # Fresh unedited empty project must NOT create a new .volproj
    app2, _ = _make_probe_app()
    app2.points.clear()
    app2._current_project_dir = str(tmp_path / "new_empty")
    Path(app2._current_project_dir).mkdir()
    assert app2.save_project_state(str(Path(app2._current_project_dir) / "fresh.txt")) is False


def test_auto_save_report_is_atomic(tmp_path):
    import interactive_app as app_mod

    app, _ = _make_probe_app()
    app._current_project_dir = str(tmp_path)
    app.txt_results = SimpleNamespace(get=lambda *a, **kw: "REPORT CONTENT\n")
    status_calls = []
    app.lbl_report_status = SimpleNamespace(configure=lambda **kw: status_calls.append(kw))
    # Bind the real _auto_save_report method
    app_mod.VolumeApp._auto_save_report(app, {})

    report_files = list(tmp_path.glob("*_report.txt"))
    assert len(report_files) == 1
    assert report_files[0].read_text(encoding="utf-8") == "REPORT CONTENT\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_core_modules_identical_between_v1_and_v2():
    this_dir = Path(__file__).resolve().parent.parent
    root_dir = this_dir.parent
    v1_dir = root_dir / "v1"
    v2_dir = root_dir / "v2"
    if not (v1_dir.is_dir() and v2_dir.is_dir()):
        pytest.skip("Sibling v1/v2 directories not present")

    shared = [
        "calculation_service.py",
        "dist_packager.py",
        "dxf_exporter.py",
        "dxf_importer.py",
        "geo_parser.py",
        "project_storage.py",
        "report_formatter.py",
        "spatial_index.py",
        "surface_classification.py",
        "volume_engine.py",
    ]
    for name in shared:
        assert (v1_dir / name).read_bytes() == (v2_dir / name).read_bytes(), (
            f"Shared core module drifted between v1 and v2: {name}"
        )


def test_calculation_service_and_report_formatter():
    from calculation_service import (
        apply_shifted_edge_extrapolation,
        parse_grid_resolution,
        prepare_calculation_inputs,
    )
    from report_formatter import format_volume_report

    # Grid resolution validation
    assert parse_grid_resolution("0,25") == (0.25, None)
    assert parse_grid_resolution("bad") == (0.2, None)
    assert parse_grid_resolution("0")[0] is None
    assert parse_grid_resolution("-1")[0] is None
    assert parse_grid_resolution("nan")[0] is None
    assert parse_grid_resolution("inf")[0] is None

    # Boundary validation on explicitly labeled two-surface points (assert specific error messages)
    pts = _make_sloping_slab_points()
    for i, p in enumerate(pts):
        p.surface_type = "top" if i % 2 else "bottom"
    res_b, err_b = prepare_calculation_inputs(pts, [True, 1, 2], is_two_surfaces=True, work_type="cut")
    assert res_b is None and "Некорректный индекс" in err_b
    res_r, err_r = prepare_calculation_inputs(pts, [0, 99, 2], is_two_surfaces=True, work_type="cut")
    assert res_r is None and "вне диапазона" in err_r
    res_d, err_d = prepare_calculation_inputs(pts, [0, 2, 2, 4], is_two_surfaces=True, work_type="cut")
    assert res_d is None and "Дублирующийся индекс" in err_d
    res_inc, err_inc = prepare_calculation_inputs(pts, [0, 2], is_two_surfaces=True, work_type="cut")
    assert res_inc is None and "Контур не завершён" in err_inc

    # Valid two-surface preparation with closing vertex
    prep, err = prepare_calculation_inputs(pts, [0, 2, 4, 6, 0], is_two_surfaces=True, work_type="cut")
    assert err is None and prep["work_type_param"] == "grading"
    assert prep["top_arr"].shape == (4, 3) and prep["bot_arr"].shape == (4, 3)

    # Shifted-edge extrapolation boundary: 0.9999 does NOT extrapolate, 0.90 DOES
    top_shifted = np.array([[0.0, 0.0, 1.0], [10.0, 0.0, 1.0], [10.0, 10.0, 1.0], [0.0, 10.0, 1.0]])
    bot_shifted = np.array([[0.5, 0.0, 0.0], [10.5, 0.0, 0.0], [10.5, 10.0, 0.0], [0.5, 10.0, 0.0]])
    strict_stub = {"overlap_ratio": 0.90, "area_2d": 90.0, "v_net": 90.0, "boundary_area_2d": 100.0}
    ext = apply_shifted_edge_extrapolation(
        strict_stub,
        top_arr=top_shifted,
        bot_arr=bot_shifted,
        bound_pts=top_shifted,
        grid_resolution=0.5,
        work_type_param="grading",
    )
    assert ext.get("extrapolated") is True
    assert ext["overlap_ratio"] == 0.90
    assert ext["strict_v_net"] == 90.0

    # Report formatting: extrapolated, partial overlap without extrapolation, and full overlap
    base_r = {
        "v_fill": 10.0, "v_cut": 0.0, "v_net": 10.0,
        "area_2d": 10.0, "top_area_3d": 10.0, "bot_area_3d": 10.0,
        "avg_thickness": 1.0, "max_thickness": 1.0, "min_thickness": 1.0,
        "custom_tin": False, "num_grid_points": 100, "grid_resolution": 0.2,
    }
    txt_full = format_volume_report({**base_r, "overlap_ratio": 0.9999}, "GeoVolume Pro")
    assert "Расчёт только в области перекрытия" not in txt_full
    assert "Экстраполяция краёв" not in txt_full

    txt_partial = format_volume_report({**base_r, "overlap_ratio": 0.9998}, "GeoVolume Pro")
    assert "Расчёт только в области перекрытия" in txt_partial

    txt_ext = format_volume_report(
        {**base_r, "extrapolated": True, "overlap_ratio": 0.88, "strict_overlap_area_2d": 8.8, "strict_v_net": 8.8},
        "GeoVolume Pro",
    )
    assert "Экстраполяция краёв" in txt_ext
    assert "Строгий объём" in txt_ext
