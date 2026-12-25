# -*- coding: utf-8 -*-
"""Regression tests for Chunk 3B (calculation, classification, contours, TIN, DXF export, atomic report)."""
import os
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import MagicMock, patch

import ezdxf
import numpy as np
import pytest

from dxf_exporter import export_tin_dxf
from geo_parser import GeoPoint
from interactive_app import VolumeApp


def _pt(x, y, h, s="auto", pid=None):
    return GeoPoint(id=pid or f"{x}:{y}:{h}", x=float(x), y=float(y), h=float(h), surface_type=s)


def _square(z, s="top", dx=0.0):
    return [_pt(x + dx, y, z, s) for x, y in ((0, 0), (2, 0), (2, 2), (0, 2))]


def _make_app(points, separate=True):
    app = VolumeApp.__new__(VolumeApp)
    app.points = list(points)
    app.boundary_indices = []
    app._selected_points = set()
    app._undo_stack = []
    app._tin_excluded = set()
    app._tin_custom_simplices = None
    app._tin_custom_surface = None
    app._tin_active_surface = None
    app._tin_simplices = None
    app._tin_pts_2d = None
    app._tin_dirty = False
    app._tin_selected_idx = None
    app._tin_patches = []
    app._is_separate_surfaces = separate
    app._raw_contours_cache = None
    app.calc_results = None
    app._current_file_path = None
    app._current_project_dir = None
    app._suppress_tab_switch = True
    app.TAB_2D = "plan"
    app.TAB_3D = "3d"
    app.TAB_DIFF = "diff"
    app.TAB_TIN = "tin"
    app.TAB_CONTOURS = "contours"
    app.ent_res = MagicMock()
    app.ent_res.get.return_value = "0.1"
    app.txt_results = MagicMock()
    app.txt_results.get.return_value = "new report"
    app.lbl_report_status = MagicMock()
    app._update_toolbar_volume_labels = MagicMock()
    app._schedule_auto_save = MagicMock()
    app._redraw_tin = MagicMock()
    app._invalidate_boundary_cache()
    return app


def test_atomic_auto_save_report_preserves_previous_on_write_error(tmp_path):
    app = _make_app(_square(1) + _square(0, "bottom"))
    app._current_project_dir = str(tmp_path)
    dst = tmp_path / f"{tmp_path.name}_report.txt"
    dst.write_text("previous report", encoding="utf-8")

    real_open = open

    class _FailingTmp:
        def __init__(self, path, mode, **kw):
            self.f = real_open(path, mode, **kw)

        def __enter__(self):
            return self

        def write(self, data):
            self.f.write(data[:3])
            raise OSError("synthetic disk full")

        def flush(self):
            self.f.flush()

        def fileno(self):
            return self.f.fileno()

        def __exit__(self, *args):
            self.f.close()

    with patch("builtins.open", side_effect=lambda p, m="r", **kw: _FailingTmp(p, m, **kw)):
        app._auto_save_report({})

    assert dst.read_text(encoding="utf-8") == "previous report"
    assert not Path(str(dst) + ".tmp").exists()
    app.lbl_report_status.configure.assert_called()


def test_atomic_manual_save_report_preserves_previous_on_write_error(tmp_path):
    app = _make_app(_square(1) + _square(0, "bottom"))
    app._current_project_dir = str(tmp_path)
    app.calc_results = {"v_net": 4.0}
    dst = tmp_path / f"{tmp_path.name}_report.txt"
    dst.write_text("previous report", encoding="utf-8")

    real_open = open

    class _FailingTmp:
        def __init__(self, path, mode, **kw):
            self.f = real_open(path, mode, **kw)

        def __enter__(self):
            return self

        def write(self, data):
            self.f.write(data[:3])
            raise OSError("synthetic disk full")

        def flush(self):
            self.f.flush()

        def fileno(self):
            return self.f.fileno()

        def __exit__(self, *args):
            self.f.close()

    with patch("interactive_app.messagebox") as mb, patch(
        "builtins.open", side_effect=lambda p, m="r", **kw: _FailingTmp(p, m, **kw)
    ):
        app._save_report_to_project()
        mb.showerror.assert_called_once()
        mb.showinfo.assert_not_called()

    assert dst.read_text(encoding="utf-8") == "previous report"
    assert not Path(str(dst) + ".tmp").exists()


def test_export_tin_dxf_respects_flipped_diagonal_over_surface_points(tmp_path):
    # Asymmetric quad where diagonal (0, 2) vs (1, 3) yields unmistakably different 3DFACE vertices.
    pts = [
        _pt(0.0, 0.0, 10.0, "top", "P1"),
        _pt(4.0, 0.0, 12.0, "top", "P2"),
        _pt(3.0, 3.0, 11.0, "top", "P3"),
        _pt(0.0, 2.0, 13.0, "top", "P4"),
    ]
    pts_arr = np.array([[p.x, p.y, p.h] for p in pts], dtype=float)
    # Explicitly flipped diagonal: (1, 3) shared by triangles [0, 1, 3] and [1, 2, 3].
    flipped_simplices = np.array([[0, 1, 3], [1, 2, 3]], dtype=int)
    calc_res = {
        "work_type": "fill",
        "v_fill": 10.0,
        "v_cut": 0.0,
        "v_net": 10.0,
        "top_surface_pts": pts_arr,
        "pts_3d": pts_arr,
        "boundary": pts_arr,
    }
    out_dxf = tmp_path / "flipped_tin.dxf"
    ok, msg = export_tin_dxf(calc_res, pts, [0, 1, 2, 3], flipped_simplices, str(out_dxf), coord_swap=False)
    assert ok is True, msg

    doc = ezdxf.readfile(str(out_dxf))
    faces = [e for e in doc.modelspace() if e.dxftype() == "3DFACE"]
    assert len(faces) == 2
    # Each face must contain vertices matching the flipped diagonal (P2=(4,0,12) and P4=(0,2,13)).
    for f in faces:
        verts = {(round(f.dxf.vtx0[0], 3), round(f.dxf.vtx0[1], 3), round(f.dxf.vtx0[2], 3)),
                 (round(f.dxf.vtx1[0], 3), round(f.dxf.vtx1[1], 3), round(f.dxf.vtx1[2], 3)),
                 (round(f.dxf.vtx2[0], 3), round(f.dxf.vtx2[1], 3), round(f.dxf.vtx2[2], 3))}
        assert (4.0, 0.0, 12.0) in verts
        assert (0.0, 2.0, 13.0) in verts


def test_export_tab_dxf_tin_filters_excluded_triangles(tmp_path):
    app = _make_app(_square(1, "top") + _square(0, "bottom"))
    app._current_project_dir = str(tmp_path)
    app.calc_results = {"v_net": 4.0}
    app._tin_simplices = np.array([[0, 1, 2], [0, 2, 3]], dtype=int)
    app._tin_excluded = {1}

    with patch("dxf_exporter.export_tin_dxf", return_value=(True, "ok")) as mock_exp, patch(
        "interactive_app.messagebox"
    ):
        app._export_tab_dxf("tin")
        passed_simps = mock_exp.call_args.args[3]
        assert np.array_equal(passed_simps, np.array([[0, 1, 2]], dtype=int))


def test_export_tab_dxf_contours_auto_and_explicit_step(tmp_path):
    app = _make_app(_square(1, "top") + _square(0, "bottom"))
    app._current_project_dir = str(tmp_path)
    app.calc_results = {"v_net": 4.0}

    app.cbo_contour_step = NS(get=lambda: "0,25")
    with patch("dxf_exporter.export_contours_dxf", return_value=(True, "ok")) as mock_exp, patch(
        "interactive_app.messagebox"
    ):
        app._export_tab_dxf("contours")
        assert mock_exp.call_args.kwargs["contour_step"] == pytest.approx(0.25)

    app.cbo_contour_step = NS(get=lambda: "Авто")
    app.contour_step = None
    with patch("dxf_exporter.export_contours_dxf", return_value=(True, "ok")) as mock_exp, patch(
        "interactive_app.messagebox"
    ):
        app._export_tab_dxf("contours")
        assert mock_exp.call_args.kwargs["contour_step"] is None


def test_failed_recalc_clears_stale_results_and_blocks_report_export(tmp_path):
    app = _make_app(_square(1, "top") + _square(0, "bottom"))
    app._current_project_dir = str(tmp_path)
    assert app.calculate_volume(silent=True) is True
    assert app.calc_results is not None

    # Move top surface far away (disjoint) and recalculate silently.
    app.points = _square(1, "top", dx=10.0) + _square(0, "bottom")
    assert app.calculate_volume(silent=True) is False
    assert app.calc_results is None
    assert app._3d_dirty is True
    assert app._diff_dirty is True
    assert app._contours_dirty is True

    with patch("interactive_app.messagebox") as mb:
        app._save_report_to_project()
        mb.showwarning.assert_called_once()


def test_two_surfaces_reject_collinear_surface():
    collinear_top = [_pt(0, 0, 2, "top"), _pt(1, 0, 2, "top"), _pt(2, 0, 2, "top")]
    app = _make_app(collinear_top + _square(0, "bottom"), separate=True)
    assert app.calculate_volume(silent=True) is False
    assert app.calc_results is None


def test_export_tin_dxf_empty_explicit_mesh_not_retriangulated(tmp_path):
    pts = _square(1, "top") + _square(0, "bottom")
    arr = np.array([[p.x, p.y, p.h] for p in pts], dtype=float)
    r = {"work_type": "grading", "v_fill": 4.0, "v_cut": 0.0, "v_net": 4.0, "top_surface_pts": arr[:4], "boundary": arr[:4]}
    out = tmp_path / "empty.dxf"
    ok, msg = export_tin_dxf(r, pts, [0, 1, 2, 3], np.empty((0, 3), dtype=int), str(out), coord_swap=False)
    assert ok is False
    assert not out.exists()


def test_point_edit_invalidates_auto_hull_calculation():
    pts = _square(1, "top") + _square(0, "bottom") + [_pt(1, 1, 1, "top"), _pt(1, 1, 0, "bottom")]
    app = _make_app(pts, separate=True)
    assert app.calculate_volume(silent=True) is True
    assert app.calc_results["v_net"] == pytest.approx(4.0)

    app.tree = MagicMock()
    app.tree.selection.return_value = ["0"]
    app.tree.item.return_value = ["1"]
    app._update_all_views = MagicMock()
    app._schedule_boundary_calc = MagicMock()
    dlg = NS(result=(pts[0].id, pts[0].x, pts[0].y, 2.0, "top"))
    with patch("interactive_app.PointEditDialog", return_value=dlg):
        app._edit_selected_point_dialog()
    assert pts[0].h == 2.0
    assert app.calc_results is None
    assert app._3d_dirty is True
    assert app._diff_dirty is True
    assert app._contours_dirty is True
    app._schedule_boundary_calc.assert_called_once()


def test_failed_calc_blocks_stale_cartogram_and_3d_png(tmp_path):
    app = _make_app(_square(1, "top") + _square(0, "bottom"))
    app._current_project_dir = str(tmp_path)
    assert app.calculate_volume(silent=True) is True
    app.points = _square(1, "top", dx=10.0) + _square(0, "bottom")
    assert app.calculate_volume(silent=True) is False

    fig = MagicMock()
    with patch("interactive_app.messagebox") as mb:
        assert app._save_tab_image(fig, app.TAB_DIFF) is False
        assert app._save_tab_image(fig, app.TAB_3D) is False
        assert mb.showwarning.call_count == 2
    assert not list(tmp_path.glob("*.png"))


def test_tin_surface_switch_preserves_exclusions_per_surface():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    app.boundary_indices = [0, 1, 2, 3]
    app.canvas_tin = MagicMock()
    app.ax_tin = MagicMock()
    app.fig_tin = MagicMock()
    app.ax_tin.get_xlim.return_value = (0, 2)
    app.ax_tin.get_ylim.return_value = (0, 2)
    app._apply_axes_theme = MagicMock()
    app._format_coord_display = MagicMock()
    app.lbl_tin_stats = MagicMock()
    app.tree_tin = MagicMock()
    app.tree_tin.get_children.return_value = []
    app._fit_tin_view = MagicMock()
    app._ensure_point_surfaces = lambda: [p.surface_type for p in app.points]
    app._is_excavation = lambda: False
    app._redraw_tin = VolumeApp._redraw_tin.__get__(app, VolumeApp)

    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin()
    assert app._tin_active_surface == "top"
    app._tin_excluded = {0}
    excluded_top_tri = tuple(sorted(int(v) for v in app._tin_simplices[0]))
    app._tin_selected_idx = 0

    app._show_top = NS(get=lambda: False)
    app._show_bottom = NS(get=lambda: True)
    app._redraw_tin()
    assert app._tin_active_surface == "bottom"
    assert len(app._tin_excluded) == 0
    assert app._tin_selected_idx is None

    # Switching back restores top's canonical triangle exclusion.
    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin()
    assert app._tin_active_surface == "top"
    assert len(app._tin_excluded) == 1
    restored_idx = next(iter(app._tin_excluded))
    assert tuple(sorted(int(v) for v in app._tin_simplices[restored_idx])) == excluded_top_tri


def test_unpaired_top_point_on_sloping_slab_classified_by_local_plane():
    pts = [_pt(x, y, x * 0.30 + z, "auto") for z in (0.0, 0.5) for x, y in ((0, 0), (5, 0), (5, 5), (0, 5))]
    pts.append(_pt(4.0, 0.0, 1.7, "auto"))
    app = _make_app(pts, separate=False)
    assert app._detect_two_surfaces_heuristic() is True
    app._auto_classify_initial()
    assert pts[-1].surface_type == "top"


def test_auto_hull_delayed_boundary_calc_actually_runs():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    app._boundary_calc_timer = "synthetic-timer"
    app._calc_boundary_silent = MagicMock()
    app.tabview = NS(get=lambda: "plan")
    app._redraw_2d = MagicMock()
    app._execute_delayed_boundary_calc()
    app._calc_boundary_silent.assert_called_once()
    assert app._boundary_calc_timer is None


def test_invalidate_marks_txt_results_stale():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    assert app.calculate_volume(silent=True) is True
    app.txt_results.reset_mock()
    app._invalidate_boundary_cache()
    assert app.calc_results is None
    app.txt_results.delete.assert_called_once()
    app.txt_results.insert.assert_called_once()
    assert "УСТАРЕЛ" in app.txt_results.insert.call_args.args[1]


def test_same_surface_delaunay_reorder_preserves_canonical_exclusion():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    app.boundary_indices = [0, 1, 2, 3]
    app.canvas_tin = MagicMock()
    app.ax_tin = MagicMock()
    app.fig_tin = MagicMock()
    app.ax_tin.get_xlim.return_value = (0, 2)
    app.ax_tin.get_ylim.return_value = (0, 2)
    app._apply_axes_theme = MagicMock()
    app._format_coord_display = MagicMock()
    app.lbl_tin_stats = MagicMock()
    app.tree_tin = MagicMock()
    app.tree_tin.get_children.return_value = []
    app._fit_tin_view = MagicMock()
    app._ensure_point_surfaces = lambda: [p.surface_type for p in app.points]
    app._is_excavation = lambda: False
    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin = VolumeApp._redraw_tin.__get__(app, VolumeApp)

    app._redraw_tin()
    app._tin_excluded = {0}
    expected = {tuple(sorted(int(v) for v in app._tin_simplices[0]))}
    before = app._tin_simplices.copy()

    app.points[2].x += 0.5
    app._invalidate_boundary_cache()
    with patch("interactive_app.Delaunay", return_value=NS(simplices=before[::-1].copy())):
        app._redraw_tin()
    actual = {tuple(sorted(int(v) for v in app._tin_simplices[i])) for i in app._tin_excluded}
    assert actual == expected


def test_reset_boundary_clears_parked_exclusions():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    app.boundary_indices = [0, 1, 2, 3]
    app.canvas_tin = MagicMock()
    app.ax_tin = MagicMock()
    app.fig_tin = MagicMock()
    app.ax_tin.get_xlim.return_value = (0, 2)
    app.ax_tin.get_ylim.return_value = (0, 2)
    app._apply_axes_theme = MagicMock()
    app._format_coord_display = MagicMock()
    app.lbl_tin_stats = MagicMock()
    app.tree_tin = MagicMock()
    app.tree_tin.get_children.return_value = []
    app._fit_tin_view = MagicMock()
    app._ensure_point_surfaces = lambda: [p.surface_type for p in app.points]
    app._is_excavation = lambda: False
    app._update_all_views = MagicMock()
    app._redraw_tin = VolumeApp._redraw_tin.__get__(app, VolumeApp)

    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin()
    app._tin_excluded = {0}
    app._show_top = NS(get=lambda: False)
    app._show_bottom = NS(get=lambda: True)
    app._redraw_tin()
    assert app._tin_excluded_by_surface.get("top")

    app._reset_boundary()
    assert not any(app._tin_excluded_by_surface.values())
    app.boundary_indices = [0, 1, 2, 3]
    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin()
    assert not app._tin_excluded


def test_tin_toggle_and_reset_invalidate_calc_results():
    points = _square(0, "boundary") + [_pt(1, 1, 2, "top")]
    app = _make_app(points, separate=False)
    app.boundary_indices = [0, 1, 2, 3]
    app._tin_simplices = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]], dtype=int)
    app._tin_pts_2d = np.array([[p.x, p.y] for p in points], dtype=float)
    assert app.calculate_volume(silent=True) is True
    assert app.calc_results is not None and app.calc_results.get("custom_tin")

    app.tree_tin = MagicMock()
    app.tree_tin.selection.return_value = ["0"]
    app.save_project_state = MagicMock()
    app._tin_toggle_selected()
    assert app._tin_excluded == {0}
    assert app.calc_results is None

    # Recalculate with exclusion, then reset exclusions — must invalidate again.
    assert app.calculate_volume(silent=True) is True
    assert app.calc_results is not None
    app._tin_reset()
    assert app._tin_excluded == set()
    assert app.calc_results is None


def test_tin_selection_follows_canonical_triangle_on_reorder():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    app.boundary_indices = [0, 1, 2, 3]
    app.canvas_tin = MagicMock()
    app.ax_tin = MagicMock()
    app.fig_tin = MagicMock()
    app.ax_tin.get_xlim.return_value = (0, 2)
    app.ax_tin.get_ylim.return_value = (0, 2)
    app._apply_axes_theme = MagicMock()
    app._format_coord_display = MagicMock()
    app.lbl_tin_stats = MagicMock()
    app.tree_tin = MagicMock()
    app.tree_tin.get_children.return_value = []
    app._fit_tin_view = MagicMock()
    app._ensure_point_surfaces = lambda: [p.surface_type for p in app.points]
    app._is_excavation = lambda: False
    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin = VolumeApp._redraw_tin.__get__(app, VolumeApp)

    app._redraw_tin()
    app._tin_selected_idx = 0
    old_tri = tuple(sorted(int(v) for v in app._tin_simplices[0]))
    before = app._tin_simplices.copy()

    app.points[2].x += 0.5
    app._invalidate_boundary_cache()
    with patch("interactive_app.Delaunay", return_value=NS(simplices=before[::-1].copy())):
        app._redraw_tin()
    assert app._tin_selected_idx is not None
    assert tuple(sorted(int(v) for v in app._tin_simplices[app._tin_selected_idx])) == old_tri


def test_loaded_default_mesh_preserves_saved_exclusion_after_project_switch():
    app = _make_app(_square(1, "top") + _square(0, "bottom"), separate=True)
    app.boundary_indices = [0, 1, 2, 3]
    app.canvas_tin = MagicMock()
    app.ax_tin = MagicMock()
    app.fig_tin = MagicMock()
    app.ax_tin.get_xlim.return_value = (0, 2)
    app.ax_tin.get_ylim.return_value = (0, 2)
    app._apply_axes_theme = MagicMock()
    app._format_coord_display = MagicMock()
    app.lbl_tin_stats = MagicMock()
    app.tree_tin = MagicMock()
    app.tree_tin.get_children.return_value = []
    app._fit_tin_view = MagicMock()
    app._ensure_point_surfaces = lambda: [p.surface_type for p in app.points]
    app._is_excavation = lambda: False
    app._show_top = NS(get=lambda: True)
    app._show_bottom = NS(get=lambda: False)
    app._redraw_tin = VolumeApp._redraw_tin.__get__(app, VolumeApp)

    app._redraw_tin()
    assert app._tin_active_surface == "top"
    app._reset_all_caches_for_new_project()
    assert app._tin_active_surface is None

    app.points = _square(2, "top") + _square(0, "bottom")
    app.boundary_indices = [0, 1, 2, 3]
    app._is_separate_surfaces = True
    app._tin_excluded = {0}
    app._tin_custom_simplices = None
    app._tin_simplices = None
    app._redraw_tin()
    assert app._tin_excluded == {0}


@pytest.mark.parametrize("grouped", [False, True])
def test_undo_tin_flip_invalidates_calc_results_and_schedules_recalc(grouped):
    points = _square(0, "boundary") + [_pt(0.5, 0.8, 2.0, "top"), _pt(1.5, 1.2, 1.0, "top")]
    app = _make_app(points, separate=False)
    app.boundary_indices = [0, 1, 2, 3]
    old = np.array([[1, 4, 0], [4, 3, 0], [2, 5, 1], [5, 4, 1], [3, 5, 2], [4, 5, 3]], dtype=int)
    new = old.copy()
    new[0] = [0, 5, 1]
    new[3] = [0, 5, 4]
    app._tin_simplices = new.copy()
    app._tin_custom_simplices = [tuple(s) for s in new]
    app._tin_pts_2d = np.array([[p.x, p.y] for p in points], dtype=float)
    app._redraw_2d = MagicMock()
    app._schedule_boundary_calc = MagicMock()
    app.lbl_tin_stats = MagicMock()
    app.tabview = NS(get=lambda: "tin")

    assert app.calculate_volume(silent=True) is True
    assert app.calc_results is not None and app.calc_results.get("custom_tin")

    flip = ("tin_flip", 0, 3, tuple(old[0]), tuple(old[3]), tuple(new[0]), tuple(new[3]))
    app._undo_stack = [("auto_flip_group", [flip])] if grouped else [flip]
    app._undo_last_action()

    assert np.array_equal(app._tin_simplices, old)
    assert app.calc_results is None
    assert app._3d_dirty is True
    assert app._diff_dirty is True
    assert app._contours_dirty is True
    app._schedule_boundary_calc.assert_called_once_with(400)



