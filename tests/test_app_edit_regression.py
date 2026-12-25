"""Regression tests for GeoVolume Pro v1 Chunk 3C (geovolume-v1-app-edit) P1 fixes."""
import ast
import copy
import math
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np

V1_DIR = Path(__file__).resolve().parents[1]
if str(V1_DIR) not in sys.path:
    sys.path.insert(0, str(V1_DIR))

from spatial_index import SpatialIndexService  # noqa: E402

APP_METHODS = {
    "_add_point_dialog",
    "_edit_selected_point_dialog",
    "_delete_selected_point",
    "_toggle_selected_point_type",
    "_get_spatial_service",
    "_invalidate_points_spatial_index",
    "_on_canvas_press",
    "_on_canvas_motion",
    "_handle_box_select_motion",
    "_handle_box_select_release",
    "_handle_contour_drag_motion",
    "_on_canvas_release",
    "_handle_point_click",
    "_undo_last_action",
    "_assign_point_surface",
    "_delete_point",
    "_remap_after_point_deletions",
    "_validate_boundary_candidate",
    "_invalidate_boundary_cache",
    "_invalidate_calc_results",
    "_update_all_views",
    "_schedule_auto_save",
    "_schedule_boundary_calc",
}


def _load_app_cls(warnings_list):
    noop = lambda *a, **k: None
    env = {
        "np": np,
        "math": math,
        "SpatialIndexService": SpatialIndexService,
        "GeoPoint": NS,
        "NavigationToolbar2Tk": type("Toolbar", (), {}),
        "messagebox": NS(
            askyesno=lambda *a, **k: True,
            showinfo=noop,
            showwarning=lambda title, msg, *a, **k: warnings_list.append((title, msg)),
            showerror=noop,
        ),
        "PointEditDialog": lambda *a, **k: NS(result=None),
        "QuickAddPointDialog": lambda *a, **k: NS(result=None),
    }
    tree = ast.parse((V1_DIR / "interactive_app.py").read_text(encoding="utf-8-sig"))
    orig = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VolumeApp")
    node = ast.ClassDef(
        name="VolumeApp",
        bases=[],
        keywords=[],
        decorator_list=[],
        body=[n for n in orig.body if isinstance(n, ast.FunctionDef) and n.name in APP_METHODS],
    )
    mod = ast.Module(
        body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node],
        type_ignores=[],
    )
    exec(compile(ast.fix_missing_locations(mod), str(V1_DIR / "interactive_app.py"), "exec"), env)
    cls = env["VolumeApp"]
    for tab in ("TABLE", "TIN", "CONTOURS", "3D", "DIFF"):
        setattr(cls, "TAB_" + tab, tab)
    return cls, env


def _evt(x=10, y=10, xdata=0, ydata=0, button=1):
    return NS(x=x, y=y, xdata=xdata, ydata=ydata, button=button, dblclick=False)


def _make_app(coords=None, boundary=(), warnings_list=None):
    warnings_list = [] if warnings_list is None else warnings_list
    cls, env = _load_app_cls(warnings_list)
    a = cls()
    coords = coords or [(0, 0), (4, 0), (4, 4), (0, 4), (5, 2)]
    a.points = [
        NS(id=chr(65 + i), y=float(y), x=float(x), h=float(i), surface_type="boundary" if i in boundary else "bottom")
        for i, (y, x) in enumerate(coords)
    ]
    a.boundary_indices = list(boundary)
    a._selected_points = set()
    a._undo_stack = []
    a._tin_excluded = set()
    a._tin_excluded_by_surface = {}
    a._tin_custom_simplices = None
    a._tin_custom_surface = None
    a._tin_simplices = None
    a._auto_save_timer = None
    a._boundary_calc_timer = None
    a._auto_save_dirty = False
    a.calc_results = {"volume": 123}
    a._boundary_path_cache = object()
    a._2d_visible_mask_cache = object()
    a.current_mode = NS(get=lambda: "select_boundary")
    a.tree = NS(selection=lambda: ["row"], item=lambda *args: (1,))
    a.tab_2d = NS(winfo_children=lambda: [])
    a._pan_start = None
    a._box_select_start = None
    a._box_select_moved = False
    a._contour_drag_source_idx = None
    a._contour_drag_pos = None
    a._contour_drag_moved = False
    a._contour_drag_target_idx = None
    a._blit_bg = None
    a._box_select_rect_artist = None
    a.canvas_2d = NS(draw_idle=lambda *a, **k: None)
    a.lbl_tin_stats = NS(configure=lambda *a, **k: None)
    a.timers = {}

    def _after(ms, cb):
        tok = max(a.timers, default=0) + 1
        a.timers[tok] = (ms, cb)
        return tok

    a.after = _after
    a.after_cancel = lambda tok: a.timers.pop(tok, None)
    noop = lambda *a, **k: None
    for name in (
        "_redraw_2d",
        "_update_table",
        "_redraw_tin",
        "_redraw_3d",
        "_redraw_diff",
        "_redraw_contours",
        "_update_toolbar_volume_labels",
        "_update_2d_selection_only",
        "_update_selection_bar",
        "_update_2d_contour_only",
        "_capture_blit_bg",
        "_execute_delayed_auto_save",
        "_execute_delayed_boundary_calc",
        "_ensure_contour_drag_artists",
        "_hide_contour_drag_artists",
    ):
        setattr(a, name, noop)
    a._is_two_surfaces = lambda *args: False
    a._is_shift_down = lambda *args: False
    a._is_ctrl_down = lambda *args: False
    a._is_point_visible_on_2d = lambda i: True
    a._get_click_tolerance = lambda: 0.1
    a._find_nearest_point = lambda y, x: min(
        ((i, math.hypot(p.y - y, p.x - x)) for i, p in enumerate(a.points)),
        key=lambda pair: pair[1],
        default=(-1, math.inf),
    )
    for name in ("line1", "line2", "ring", "guide"):
        setattr(a, "_contour_drag_" + name, NS(set_data=noop, set_visible=noop))
    return a, env, warnings_list


def test_delete_preserves_undo_identity_both_paths():
    for path in ("table", "canvas"):
        a, _, _ = _make_app()
        a.points[2].surface_type = "top"
        a._assign_point_surface(1, "top")
        if path == "table":
            a._delete_selected_point()
        else:
            a._delete_point(0)
        a._undo_last_action()
        assert [(p.id, p.surface_type) for p in a.points[:2]] == [("B", "bottom"), ("C", "top")]


def test_delete_removed_vertex_drops_undo_entry_safely():
    a, _, _ = _make_app(coords=[(0, 0), (4, 0), (4, 4), (0, 4)], boundary=range(4))
    a._handle_point_click(_evt(xdata=0, ydata=4))  # remove D (idx=3)
    a._delete_point(3)  # delete D itself
    assert len(a._undo_stack) == 0
    a._undo_last_action()
    assert a.boundary_indices == [0, 1, 2]
    assert all(0 <= i < len(a.points) for i in a.boundary_indices)


def test_delete_earlier_point_remaps_boundary_remove_undo():
    a, _, _ = _make_app(coords=[(0, 0), (4, 0), (4, 4), (0, 4)], boundary=range(4))
    a._handle_point_click(_evt(xdata=0, ydata=4))  # remove D (idx=3, pos=3)
    a._delete_point(0)  # delete A (idx=0)
    a._undo_last_action()
    assert a.boundary_indices == [0, 1, 2]
    assert a.points[2].id == "D"
    assert a.points[2].surface_type == "boundary"


def test_delete_drops_incompatible_tin_flip_undo():
    a, _, _ = _make_app(boundary=range(4))
    flip = ("tin_flip", 0, 1, (0, 1, 2), (0, 2, 3), (0, 1, 3), (1, 2, 3))
    a._undo_stack = [flip, ("auto_flip_group", [flip])]
    a._delete_point(0)
    assert a._undo_stack == []


def test_table_delete_remaps_canvas_selection():
    a, _, _ = _make_app(coords=[(0, 0), (4, 0), (4, 4)])
    a._selected_points = {1}  # B selected on canvas
    a._delete_selected_point()  # A deleted in table
    assert a._selected_points == {0}
    a._delete_point()  # deletes selected B
    assert [p.id for p in a.points] == ["C"]
    assert a._selected_points == set()


def test_undo_restores_boundary_order_click_assign_and_batch():
    for mode in ("click", "assign", "batch"):
        a, _, _ = _make_app(boundary=range(4))
        if mode == "click":
            a._handle_point_click(_evt(xdata=4, ydata=0))
        elif mode == "assign":
            a._assign_point_surface(1, "top")
        else:
            a._selected_points = {1, 2}
            a._assign_point_surface(-1, "top")
        a._undo_last_action()
        assert a.boundary_indices == [0, 1, 2, 3], f"{mode}: {a.boundary_indices}"
        assert all(a.points[i].surface_type == "boundary" for i in range(4))


def test_undo_batch_assign_after_deleting_earlier_boundary_point():
    a, _, _ = _make_app(coords=[(0, 0), (4, 0), (4, 4), (0, 4)], boundary=range(4))
    a._selected_points = {1, 2}
    a._assign_point_surface(-1, "top")  # removes B (pos=1) and C (pos=1)
    a._delete_point(0)  # deletes A (idx=0)
    a._undo_last_action()
    assert a.boundary_indices == [0, 1, 2]
    assert [a.points[i].id for i in a.boundary_indices] == ["B", "C", "D"]


def test_undo_historical_order_after_sequential_removals_and_delete():
    coords = [(0, 0), (2, 0), (4, 0), (4, 4), (0, 4), (5, 2)]
    for via in ("click", "assign"):
        a, _, _ = _make_app(coords=coords, boundary=range(5))
        if via == "click":
            a._handle_point_click(_evt(xdata=2, ydata=0))  # remove B (1)
            a._handle_point_click(_evt(xdata=0, ydata=0))  # remove A (0)
        else:
            a._assign_point_surface(1, "top")
            a._assign_point_surface(0, "top")
        a._delete_point(2)  # delete C (2)
        a._undo_last_action()
        a._undo_last_action()
        assert [a.points[i].id for i in a.boundary_indices] == ["A", "B", "D", "E"], via


def test_undo_boundary_replace_and_add_snapshots_after_delete():
    coords = [(0, 0), (4, 0), (4, 4), (0, 4), (2, 2), (6, 2)]
    a, _, _ = _make_app(coords=coords, boundary=range(4))
    # Replace vertex 0 (A) with concave point 4 (E)
    a._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a._on_canvas_motion(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a._on_canvas_release(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    assert [a.points[i].id for i in a.boundary_indices] == ["E", "B", "C", "D"]
    # Add point 5 (F) to boundary
    a._handle_point_click(_evt(xdata=6, ydata=2))
    assert [a.points[i].id for i in a.boundary_indices] == ["E", "B", "C", "D", "F"]
    # Delete B (idx 1)
    a._delete_point(1)
    assert [a.points[i].id for i in a.boundary_indices] == ["E", "C", "D", "F"]
    # Undo add F
    a._undo_last_action()
    assert [a.points[i].id for i in a.boundary_indices] == ["E", "C", "D"]
    # Undo replace A -> E
    a._undo_last_action()
    assert [a.points[i].id for i in a.boundary_indices] == ["A", "C", "D"]


def test_undo_boundary_replace_after_deleting_one_participant():
    coords = [(0, 0), (4, 0), (4, 4), (2, 0), (0, 2)]
    # Case 1: delete replacement target (4), surviving old vertex (0) must return to boundary
    a1, _, _ = _make_app(coords=coords, boundary=(0, 1, 2))
    a1._undo_stack.append(("boundary_insert", 1, 3, "auto", [0, 1, 2]))
    a1.boundary_indices = [0, 3, 1, 2]
    a1.points[3].surface_type = "boundary"
    a1._undo_stack.append(("boundary_replace", 0, 0, 4, "auto", "boundary", [0, 3, 1, 2]))
    a1.boundary_indices = [4, 3, 1, 2]
    a1.points[4].surface_type = "boundary"
    a1.points[0].surface_type = "auto"
    a1._delete_point(4)
    a1._undo_last_action()  # undo replace
    assert [a1.points[i].id for i in a1.boundary_indices] == ["A", "D", "B", "C"]
    assert a1.points[0].surface_type == "boundary"
    a1._undo_last_action()  # undo insert
    assert [a1.points[i].id for i in a1.boundary_indices] == ["A", "B", "C"]
    assert a1.points[0].surface_type == "boundary"
    assert a1.points[3].surface_type == "auto"

    # Case 2: delete original vertex (0), surviving target (4) must revert to auto outside boundary
    a2, _, _ = _make_app(coords=coords, boundary=(0, 1, 2))
    a2._undo_stack.append(("boundary_insert", 1, 3, "auto", [0, 1, 2]))
    a2.boundary_indices = [0, 3, 1, 2]
    a2.points[3].surface_type = "boundary"
    a2._undo_stack.append(("boundary_replace", 0, 0, 4, "auto", "boundary", [0, 3, 1, 2]))
    a2.boundary_indices = [4, 3, 1, 2]
    a2.points[4].surface_type = "boundary"
    a2.points[0].surface_type = "auto"
    a2._delete_point(0)
    a2._delete_point(0)  # second consecutive delete ensures _ri(None) is safe
    a2._undo_last_action()
    pt_e = next(p for p in a2.points if p.id == "E")
    assert pt_e.surface_type == "auto"
    assert pt_e.id not in [a2.points[i].id for i in a2.boundary_indices]


def _assert_boundary_consistent(a):
    bset = set(a.boundary_indices)
    for i, p in enumerate(a.points):
        assert (i in bset) == (p.surface_type == "boundary"), (
            f"Mismatch at {i} ({p.id}): in_boundary={i in bset}, surface_type={p.surface_type}, b={a.boundary_indices}"
        )


def test_undo_consistency_with_dialog_add_edit_and_table_toggle():
    coords = [(0, 0), (4, 0), (4, 4), (0, 4), (2, 2)]

    # 1. Add boundary point F after drag replace -> clears incompatible undo, preserves F
    a1, env1, _ = _make_app(coords=coords, boundary=(0, 1, 2))
    a1._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a1._on_canvas_motion(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a1._on_canvas_release(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    env1["PointEditDialog"] = lambda *args, **kw: NS(result=("F", 6.0, 6.0, 1.0, "boundary"))
    a1._add_point_dialog()
    assert a1._undo_stack == []
    a1._undo_last_action()
    assert [a1.points[i].id for i in a1.boundary_indices] == ["E", "B", "C", "F"]
    _assert_boundary_consistent(a1)

    # 2. Quick-add boundary point F after drag replace -> clears incompatible undo
    a1q, env1q, _ = _make_app(coords=coords, boundary=(0, 1, 2))
    a1q._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a1q._on_canvas_motion(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a1q._on_canvas_release(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a1q.current_mode = NS(get=lambda: "add_point")
    env1q["QuickAddPointDialog"] = lambda *args, **kw: NS(result=("F", 6.0, 6.0, 1.0, "boundary"))
    a1q._handle_point_click(_evt())
    assert a1q._undo_stack == []
    _assert_boundary_consistent(a1q)

    # 3. Edit B from boundary -> top via dialog -> Undo reverts edit first, then replace
    a2, env2, _ = _make_app(coords=coords, boundary=(0, 1, 2))
    a2._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a2._on_canvas_motion(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a2._on_canvas_release(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a2.tree = NS(selection=lambda: ["row"], item=lambda *args: (2,))  # B (idx 1)
    env2["PointEditDialog"] = lambda *args, **kw: NS(result=("B", 0.0, 4.0, 1.0, "top"))
    a2._edit_selected_point_dialog()
    _assert_boundary_consistent(a2)
    a2._undo_last_action()
    assert [a2.points[i].id for i in a2.boundary_indices] == ["E", "B", "C"]
    _assert_boundary_consistent(a2)
    a2._undo_last_action()
    assert [a2.points[i].id for i in a2.boundary_indices] == ["A", "B", "C"]
    _assert_boundary_consistent(a2)

    # 4. Toggle B from boundary -> auto in table -> Undo reverts toggle first, then replace
    a3, _, _ = _make_app(coords=coords, boundary=(0, 1, 2))
    a3._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a3._on_canvas_motion(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a3._on_canvas_release(_evt(x=20, y=20, xdata=2, ydata=2, button=3))
    a3.tree = NS(selection=lambda: ["row"], item=lambda *args: (2,))  # B (idx 1)
    a3._toggle_selected_point_type()
    _assert_boundary_consistent(a3)
    a3._undo_last_action()
    assert [a3.points[i].id for i in a3.boundary_indices] == ["E", "B", "C"]
    _assert_boundary_consistent(a3)
    a3._undo_last_action()
    assert [a3.points[i].id for i in a3.boundary_indices] == ["A", "B", "C"]
    _assert_boundary_consistent(a3)


def test_undo_schedules_recalc_in_two_surfaces_mode_without_boundary():
    coords = [(0, 0), (4, 0), (4, 4), (0, 4)] * 2
    for via in ("dialog", "toggle", "assign"):
        a, env, _ = _make_app(coords=coords, boundary=())
        for i, p in enumerate(a.points):
            p.surface_type = "top" if i < 4 else "bottom"
        a._is_two_surfaces = lambda: True
        a.tree = NS(selection=lambda: ["row"], item=lambda *args: (1,))
        if via == "dialog":
            env["PointEditDialog"] = lambda *args, **kw: NS(result=("A", 0.0, 0.0, 0.0, "bottom"))
            a._edit_selected_point_dialog()
        elif via == "toggle":
            a._toggle_selected_point_type()
        else:
            a._assign_point_surface(0, "bottom")
        assert a._boundary_calc_timer is not None, via
        # Simulate completed recalc before Undo
        a._boundary_calc_timer = None
        a.calc_results = {"volume": 42.0}
        a._undo_last_action()
        assert a.points[0].surface_type == "top", via
        assert a.calc_results is None, via
        assert a._boundary_calc_timer is not None, f"Undo did not schedule recalc for {via}"


def test_coordinate_edit_invalidates_spatial_cache():
    a, env, _ = _make_app()
    svc = a._get_spatial_service()
    assert list(svc._ensure_coords()[0]) == [0.0, 0.0]
    env["PointEditDialog"] = lambda *args, **kw: NS(result=("A", 20.0, 30.0, 1.0, "bottom"))
    a._edit_selected_point_dialog()
    assert list(svc._ensure_coords()[0]) == [30.0, 20.0]
    assert a._2d_visible_mask_cache is None


def test_quick_add_invalidates_caches_and_schedules_both_modes():
    for two_surf in (False, True):
        a, env, _ = _make_app(boundary=() if two_surf else range(4))
        a._is_two_surfaces = lambda *args, v=two_surf: v
        a.current_mode = NS(get=lambda: "add_point")
        svc = a._get_spatial_service()
        svc._ensure_coords()
        env["QuickAddPointDialog"] = lambda *args, **kw: NS(result=("new", 2.0, 2.0, 100.0, "bottom"))
        a._handle_point_click(_evt())
        assert len(a.points) == 6
        assert a.calc_results is None
        assert a._boundary_path_cache is None
        assert a._2d_visible_mask_cache is None
        assert a._auto_save_dirty is True
        assert a._boundary_calc_timer is not None
        assert list(svc._ensure_coords()[5]) == [2.0, 2.0]


def test_box_select_outside_axes_and_nonfinite():
    a, _, _ = _make_app()
    a.current_mode = NS(get=lambda: "box_select")
    # Outside axes press -> motion -> release
    a._on_canvas_press(_evt(x=0, y=0, xdata=None, ydata=None))
    assert a._box_select_start is None
    a._on_canvas_motion(_evt(x=20, y=20, xdata=2.0, ydata=2.0))
    a._on_canvas_release(_evt(x=20, y=20, xdata=2.0, ydata=2.0))
    # NaN / Inf press
    for bad in (float("nan"), float("inf")):
        a._on_canvas_press(_evt(x=0, y=0, xdata=bad, ydata=1.0))
        assert a._box_select_start is None
    # Corrupted state directly passed to motion/release
    rect = NS(visible=True, set_visible=lambda v: setattr(rect, "visible", v))
    a._box_select_rect_artist = rect
    a._box_select_start = (None, None, 0, 0)
    a._handle_box_select_motion(_evt(x=20, y=20, xdata=2.0, ydata=2.0))
    assert a._box_select_start is None
    assert rect.visible is False
    a._box_select_start = (0.0, 0.0, 0, 0)
    a._box_select_moved = True
    a._handle_box_select_release(_evt(x=20, y=20, xdata=float("nan"), ydata=2.0))
    assert a._box_select_start is None
    assert rect.visible is False


def test_contour_drag_rejects_self_intersecting_and_collinear_allows_concave():
    # Self-intersecting drag: (0,0)->(5,2) crosses edge (4,4)-(0,4)
    warnings = []
    a, _, warnings = _make_app(boundary=range(4), warnings_list=warnings)
    before_pts = copy.deepcopy(a.points)
    a._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a._on_canvas_motion(_evt(x=30, y=30, xdata=5, ydata=2, button=3))
    a._on_canvas_release(_evt(x=30, y=30, xdata=5, ydata=2, button=3))
    assert a.boundary_indices == [0, 1, 2, 3]
    assert a._undo_stack == []
    assert a._auto_save_dirty is False
    assert a.calc_results == {"volume": 123}
    assert [(p.surface_type) for p in a.points] == [p.surface_type for p in before_pts]
    assert len(warnings) == 1

    # Collinear drag: target (2, 0) lies on edge (0,0)-(4,0) -> zero-area? No, [4,1,2,3] has (2,0),(4,0),(4,4),(0,4) which IS a valid trapezoid!
    # Use collinear quad (0,0),(4,0),(4,4),(0,4) with vertex 2 replaced by (2,2) -> wait, [0,1,4,3] is valid concave!
    # Use vertex 0 dragged to (4, 2) on edge (4,0)-(4,4) -> collinear vertex on edge, valid non-zero area?
    # Use degenerate triangle + collinear 4th point: [(0,0),(2,0),(4,0),(6,0),(1,1)] drag 4 to (8,0)
    a_deg, _, w_deg = _make_app(coords=[(0, 0), (2, 0), (4, 0), (1, 1), (6, 0)], boundary=range(4), warnings_list=[])
    a_deg._on_canvas_press(_evt(xdata=1, ydata=1, button=3))
    a_deg._on_canvas_motion(_evt(x=30, y=30, xdata=6, ydata=0, button=3))
    a_deg._on_canvas_release(_evt(x=30, y=30, xdata=6, ydata=0, button=3))
    assert a_deg.boundary_indices == [0, 1, 2, 3]
    assert len(w_deg) == 1

    # Valid concave simple drag: (0,0)->(2,2) gives [4,1,2,3] = (2,2),(4,0),(4,4),(0,4)
    a_ok, _, w_ok = _make_app(coords=[(0, 0), (4, 0), (4, 4), (0, 4), (2, 2)], boundary=range(4), warnings_list=[])
    a_ok._on_canvas_press(_evt(xdata=0, ydata=0, button=3))
    a_ok._on_canvas_motion(_evt(x=30, y=30, xdata=2, ydata=2, button=3))
    a_ok._on_canvas_release(_evt(x=30, y=30, xdata=2, ydata=2, button=3))
    assert a_ok.boundary_indices == [4, 1, 2, 3]
    assert len(w_ok) == 0
    assert a_ok._auto_save_dirty is True
    assert a_ok.calc_results is None
    assert a_ok._undo_stack[-1][0] == "boundary_replace"
