"""Regression tests for VolumeApp project I/O, autosave flush, and selector sync."""
import ast
import copy
import glob
import math
import os
import sys
from pathlib import Path
from types import MethodType, SimpleNamespace as NS
from unittest.mock import Mock, patch

import numpy as np
import pytest

V1_DIR = Path(__file__).resolve().parents[1]
SOURCE = V1_DIR / "interactive_app.py"


def _load_volume_app_methods(names, extra_env=None):
    tree = ast.parse(SOURCE.read_text(encoding="utf-8-sig"))
    cls = next(
        n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VolumeApp"
    )
    env = {
        "os": os,
        "glob": glob,
        "math": math,
        "np": np,
        "GeoPoint": lambda **kw: NS(**kw),
        "messagebox": Mock(),
        "ProjectStorageService": NS(
            load_project_file=Mock(return_value=None),
            save_project_file=Mock(return_value=True),
            strip_date_from_folder_name=lambda s: s,
        ),
    }
    if extra_env:
        env.update(extra_env)
    module = ast.Module(
        body=[
            n
            for n in cls.body
            if isinstance(n, ast.FunctionDef) and n.name in names
        ],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)
    exec(compile(module, str(SOURCE), "exec"), env)
    return env


def _make_data(x):
    return {"points": [{"id": "p", "x": x, "y": 0, "h": 0}], "boundary_indices": []}


class _Harness:
    def __init__(self, tmp_path: Path):
        self.old = str(tmp_path / "A.volproj")
        self.new = str(tmp_path / "B.volproj")
        self.disk = {self.old: _make_data(1), self.new: _make_data(2)}
        self.messages = Mock()
        self.env = _load_volume_app_methods(
            {
                "load_project_from_file",
                "_execute_delayed_auto_save",
                "_schedule_auto_save",
                "_on_cbo_project_selected",
                "save_project_state",
                "load_file",
                "_import_dxf_file",
                "_reset_all_caches_for_new_project",
            },
            extra_env={
                "messagebox": self.messages,
                "ProjectStorageService": NS(
                    load_project_file=lambda p: copy.deepcopy(self.disk.get(p)),
                    save_project_file=self._save_file,
                    strip_date_from_folder_name=lambda s: s,
                ),
            },
        )
        self.fail_save = False
        self.raise_save = False
        self.save_calls = []
        self.app = NS(
            points=[NS(id="p", x=9.0, y=0.0, h=0.0, surface_type="auto")],
            _current_file_path=self.old,
            _current_project_dir=str(tmp_path),
            _auto_save_timer="pending",
            _auto_save_dirty=False,
            boundary_indices=[],
            _column_mapping=None,
            _selected_points=set(),
            _undo_stack=[],
            _tin_excluded=set(),
            after_cancel=Mock(),
            _reset_all_caches_for_new_project=Mock(),
            _save_last_active_project_name=Mock(),
            _invalidate_boundary_cache=Mock(),
            lbl_file_info=Mock(),
            _update_all_views=Mock(),
            after=Mock(return_value="timer-2"),
        )
        for name in (
            "load_project_from_file",
            "_execute_delayed_auto_save",
            "_schedule_auto_save",
            "_on_cbo_project_selected",
            "load_file",
            "_import_dxf_file",
        ):
            setattr(self.app, name, MethodType(self.env[name], self.app))
        self.app.save_project_state = Mock(side_effect=self._save_state)

    def _save_file(self, path, data):
        if self.raise_save:
            raise OSError("disk full")
        if self.fail_save:
            return False
        self.disk[path] = copy.deepcopy(data)
        return True

    def _save_state(self, path):
        self.save_calls.append(path)
        if self.raise_save:
            raise OSError("disk full")
        if self.fail_save:
            return False
        self.disk[path] = _make_data(self.app.points[0].x)
        return True


def test_retry_after_failed_flush_preserves_and_saves_edit(tmp_path):
    h = _Harness(tmp_path)
    h.fail_save = True

    assert h.app.load_project_from_file(h.new) is False
    assert h.app.points[0].x == 9.0
    assert h.app._auto_save_timer is None
    assert h.app._auto_save_dirty is True
    assert h.disk[h.old]["points"][0]["x"] == 1

    # On retry, save succeeds and unsaved edit is flushed before switching.
    h.fail_save = False
    assert h.app.load_project_from_file(h.new) is True
    assert len(h.save_calls) == 2
    assert h.disk[h.old]["points"][0]["x"] == 9.0
    assert h.app.points[0].x == 2.0
    assert h.app._auto_save_dirty is False


def test_failed_delayed_autosave_blocks_switch_until_saved(tmp_path):
    h = _Harness(tmp_path)
    h.fail_save = True

    h.app._execute_delayed_auto_save()
    assert h.app._auto_save_timer is None
    assert h.app._auto_save_dirty is True

    # Switching while disk is still unwritable must fail closed.
    assert h.app.load_project_from_file(h.new) is False
    assert h.app.points[0].x == 9.0
    assert h.disk[h.old]["points"][0]["x"] == 1

    # Once save succeeds, switch flushes edits first.
    h.fail_save = False
    assert h.app.load_project_from_file(h.new) is True
    assert h.disk[h.old]["points"][0]["x"] == 9.0
    assert h.app.points[0].x == 2.0


def test_delayed_autosave_exception_marks_dirty(tmp_path):
    h = _Harness(tmp_path)
    h.raise_save = True

    h.app._execute_delayed_auto_save()
    assert h.app._auto_save_dirty is True
    assert h.app.load_project_from_file(h.new) is False
    assert h.app.points[0].x == 9.0


def test_same_project_reload_flushes_and_rereads_latest(tmp_path):
    h = _Harness(tmp_path)

    assert h.app.load_project_from_file(h.old) is True
    assert h.disk[h.old]["points"][0]["x"] == 9.0
    assert h.app.points[0].x == 9.0

    # Subsequent save must keep 9.0, not revert to stale 1.0.
    assert h.app.save_project_state(h.old) is True
    assert h.disk[h.old]["points"][0]["x"] == 9.0


def test_same_project_reload_via_source_txt_flushes_volproj(tmp_path):
    proj_dir = tmp_path / "ProjA"
    proj_dir.mkdir()
    src_txt = proj_dir / "survey.txt"
    src_txt.write_text("p 1 0 0", encoding="utf-8")
    volproj = proj_dir / "ProjA.volproj"

    h = _Harness(proj_dir)
    h.disk = {str(volproj): _make_data(1)}
    h.app._current_file_path = str(src_txt)
    h.app._current_project_dir = str(proj_dir)
    h.app._get_project_file_path = lambda _p: str(volproj)

    def _save_to_volproj(_p):
        h.save_calls.append(str(volproj))
        h.disk[str(volproj)] = _make_data(h.app.points[0].x)
        return True

    h.app.save_project_state = Mock(side_effect=_save_to_volproj)
    assert h.app.load_project_from_file(str(volproj)) is True
    assert h.disk[str(volproj)]["points"][0]["x"] == 9.0
    assert h.app.points[0].x == 9.0


def test_failed_project_selection_preserves_files_and_restores_combo(tmp_path):
    h = _Harness(tmp_path)
    state = NS(project="B", files="A")
    h.app._current_project_dir = str(tmp_path / "A")
    h.app._project_folders = {
        "A": str(tmp_path / "A"),
        "B": str(tmp_path / "B"),
    }
    h.app.cbo_projects = NS(
        get=lambda: state.project,
        set=lambda v: setattr(state, "project", v),
    )
    h.app._update_files_combobox_for_project = lambda p: setattr(
        state, "files", os.path.basename(p)
    )
    h.app.load_project_from_folder = Mock(return_value=False)

    h.app._on_cbo_project_selected("B")
    assert state.project == "A"
    assert state.files == "A"
    assert h.app._current_file_path == h.old


def test_successful_project_selection_updates_files_combo(tmp_path):
    h = _Harness(tmp_path)
    state = NS(project="B", files="A")
    h.app._project_folders = {
        "A": str(tmp_path / "A"),
        "B": str(tmp_path / "B"),
    }
    h.app.cbo_projects = NS(
        get=lambda: state.project,
        set=lambda v: setattr(state, "project", v),
    )
    h.app._update_files_combobox_for_project = lambda p: setattr(
        state, "files", os.path.basename(p)
    )
    h.app.load_project_from_folder = Mock(return_value=True)

    h.app._on_cbo_project_selected("B")
    assert state.files == "B"


def test_load_file_and_dxf_import_retry_after_failed_flush(tmp_path):
    data_file = tmp_path / "new.txt"
    data_file.write_text("p2 5 0 0", encoding="utf-8")
    h = _Harness(tmp_path)
    h.env["load_points_from_file"] = lambda *_a, **_kw: (
        [NS(id="p2", x=5.0, y=0.0, h=0.0, surface_type="auto")],
        None,
    )
    h.app._file_has_data_lines = lambda _p: True
    h.app._auto_classify_initial = Mock()
    h.app._select_tab = Mock()
    h.app.TAB_2D = "2d"
    h.fail_save = True

    assert h.app.load_file(str(data_file)) is False
    assert h.app._auto_save_dirty is True
    assert h.app.points[0].x == 9.0

    # DXF import retry must also respect _auto_save_dirty.
    dxf_dlg = NS(
        result_points=[NS(id="p3", x=7.0, y=0.0, h=0.0, surface_type="top")],
        result_boundary=None,
        is_two_surfaces=False,
    )
    h.app.wait_window = Mock()
    with patch.dict(
        sys.modules,
        {"ui_dialogs": NS(DxfImportDialog=Mock(return_value=dxf_dlg))},
    ):
        assert h.app._import_dxf_file(str(tmp_path / "survey.dxf")) is False
        assert h.app._auto_save_dirty is True
        assert h.app.points[0].x == 9.0

        h.fail_save = False
        assert h.app._import_dxf_file(str(tmp_path / "survey.dxf")) is True
        assert h.disk[h.old]["points"][0]["x"] == 9.0
        assert h.app.points[0].x == 7.0
        assert h.app._auto_save_dirty is False


def test_invalid_schema_preserves_timer_and_dirty_flag(tmp_path):
    h = _Harness(tmp_path)
    h.app._auto_save_dirty = True
    for changes in (
        {"points": "bad"},
        {"points": [{"x": float("nan"), "y": 0, "h": 0}]},
        {"boundary_indices": [True]},
        {"boundary_indices": [1]},
        {"tin_simplices": [[0, 0, 0]]},
        {"tin_excluded": [False]},
    ):
        h.disk[h.new] = dict(_make_data(2), **changes)
        assert h.app.load_project_from_file(h.new) is False
        assert h.app.points[0].x == 9.0
        assert h.app._auto_save_timer == "pending"
        assert h.app._auto_save_dirty is True
        h.app._reset_all_caches_for_new_project.assert_not_called()
        assert h.save_calls == []


def _make_full_real_app(tmp_path: Path):
    proj_dir = tmp_path / "A"
    proj_dir.mkdir()
    disk = {}
    calls = []

    def save(path, data):
        calls.append(path)
        disk[path] = copy.deepcopy(data)
        return True

    def load(path):
        return copy.deepcopy(disk.get(path))

    names = {
        "save_project_state",
        "load_project_from_file",
        "_get_project_file_path",
        "_schedule_auto_save",
        "_execute_delayed_auto_save",
        "_on_cbo_project_selected",
        "_delete_point",
        "_remap_after_point_deletions",
        "_on_closing",
    }
    env = _load_volume_app_methods(
        names,
        extra_env={
            "sys": sys,
            "os": NS(
                environ={},
                path=NS(
                    **{
                        n: getattr(os.path, n)
                        for n in (
                            "basename",
                            "dirname",
                            "join",
                            "splitext",
                            "abspath",
                            "normcase",
                        )
                    },
                    exists=lambda p: p in disk,
                ),
                _exit=Mock(),
            ),
            "ProjectStorageService": NS(
                save_project_file=save,
                load_project_file=load,
                strip_date_from_folder_name=lambda s: s,
            ),
            "messagebox": NS(
                showerror=Mock(),
                askyesno=Mock(return_value=True),
            ),
        },
    )
    app_cls = type("App", (), {n: env[n] for n in names})
    a = app_cls()
    a._current_project_dir = str(proj_dir)
    a._current_file_path = os.path.join(str(proj_dir), "A.volproj")
    a._current_project_file_path = None
    a.points = [NS(id="1", x=1.0, y=2.0, h=3.0, surface_type="auto")]
    a.boundary_indices = []
    a._tin_excluded = set()
    a._tin_simplices = None
    a._tin_custom_simplices = None
    a._column_mapping = None
    a._auto_save_timer = None
    a._auto_save_dirty = False
    a._selected_points = set()
    a._strip_date_from_folder_name = lambda s: s
    a._is_two_surfaces = lambda: False
    a.after = lambda *_args: "timer"
    a.after_cancel = Mock()
    a._reset_all_caches_for_new_project = lambda: (
        setattr(a, "_auto_save_dirty", False),
        setattr(a, "_current_project_file_path", None),
    )
    a._save_last_active_project_name = Mock()
    a._update_all_views = Mock()
    a.lbl_file_info = NS(configure=Mock())
    a.quit = Mock()
    a.destroy = Mock()
    for n in (
        "_update_selection_bar",
        "_invalidate_points_spatial_index",
        "_invalidate_boundary_cache",
    ):
        setattr(a, n, Mock())
    assert a.save_project_state() is True
    calls.clear()
    return a, disk, calls


def test_noncanonical_volproj_reload_saves_and_rereads_same_file(tmp_path):
    a, disk, calls = _make_full_real_app(tmp_path)
    canonical = a._current_file_path
    original = os.path.join(a._current_project_dir, "renamed.volproj")
    disk[original] = copy.deepcopy(disk[canonical])
    disk[original]["source_file"] = ""

    assert a.load_project_from_file(original) is True
    assert a._current_project_file_path == original

    a.points[0].h = 99.0
    a._schedule_auto_save()
    assert a.load_project_from_file(original) is True
    assert calls == [original]
    assert disk[original]["points"][0]["h"] == 99.0
    assert a.points[0].h == 99.0
    assert a._auto_save_dirty is False

    # Subsequent save must keep updating renamed.volproj with 99.0.
    assert a.save_project_state() is True
    assert disk[original]["points"][0]["h"] == 99.0


def test_noncanonical_volproj_with_custom_get_project_path_rereads_saved(tmp_path):
    a, disk, calls = _make_full_real_app(tmp_path)
    canonical = a._current_file_path
    original = os.path.join(a._current_project_dir, "renamed.volproj")
    disk[original] = copy.deepcopy(disk[canonical])
    disk[original]["source_file"] = ""

    assert a.load_project_from_file(original) is True
    # Simulate an override that always saves to the canonical path.
    a._get_project_file_path = lambda _p: canonical
    a.points[0].h = 77.0
    a._schedule_auto_save()
    assert a.load_project_from_file(original) is True
    assert calls == [canonical]
    assert disk[canonical]["points"][0]["h"] == 77.0
    assert a.points[0].h == 77.0
    assert a._current_project_file_path == canonical


def test_delete_last_point_autosave_persists_empty_project(tmp_path):
    a, disk, calls = _make_full_real_app(tmp_path)
    path = a._current_file_path

    a._delete_point(0)
    assert a.points == []
    assert a._auto_save_dirty is True

    a._execute_delayed_auto_save()
    assert calls == [path]
    assert disk[path]["points"] == []
    assert a._auto_save_dirty is False

    assert a.load_project_from_file(path) is True
    assert a.points == []


def test_delete_last_point_switch_before_timer_persists_empty_project(tmp_path):
    a, disk, calls = _make_full_real_app(tmp_path)
    path = a._current_file_path

    a._delete_point(0)
    assert a.points == []
    assert a.load_project_from_file(path) is True
    assert calls == [path]
    assert disk[path]["points"] == []
    assert a.points == []
    assert a._auto_save_dirty is False


def test_empty_project_without_edits_does_not_create_file(tmp_path):
    a, disk, calls = _make_full_real_app(tmp_path)
    new_path = os.path.join(str(tmp_path / "Empty"), "Empty.volproj")
    a._current_project_dir = str(tmp_path / "Empty")
    a._current_file_path = new_path
    a._current_project_file_path = None
    a.points = []
    a._auto_save_dirty = False
    a._auto_save_timer = None

    assert a.save_project_state() is False
    assert calls == []
    assert new_path not in disk


def test_delete_last_point_close_saves_empty_project(tmp_path):
    a, disk, calls = _make_full_real_app(tmp_path)
    path = a._current_file_path
    a._delete_point(0)
    assert a.points == []

    # Bypass the pytest guard in _on_closing using a clean modules dict.
    env_sys = NS(modules={})
    orig_fn = a._on_closing.__func__
    with patch.dict(orig_fn.__globals__, {"sys": env_sys}):
        a._on_closing()
    assert calls == [path]
    assert disk[path]["points"] == []
    assert a._auto_save_dirty is False


def _make_same_folder_two_projects_app(tmp_path: Path):
    import json
    import re
    import shutil
    from typing import Any, Dict, List, Optional, Tuple

    folder = tmp_path / "A"
    folder.mkdir()
    source = folder / "survey.csv"
    source.write_text("1,100000,1000000,1\n", encoding="utf-8")
    custom = folder / "z-custom.volproj"
    other = folder / "b-other.volproj"

    def _pt(h):
        return NS(id="1", x=100000.0, y=1000000.0, h=h, surface_type="auto")

    for p, h in ((custom, 10.0), (other, 20.0)):
        p.write_text(
            json.dumps({"source_file": "survey.csv", "points": [vars(_pt(h))]}),
            encoding="utf-8",
        )

    storage_tree = ast.parse((V1_DIR / "project_storage.py").read_text(encoding="utf-8-sig"))
    storage_cls = next(
        n
        for n in storage_tree.body
        if isinstance(n, ast.ClassDef) and n.name == "ProjectStorageService"
    )
    ns = {
        "os": os,
        "glob": glob,
        "json": json,
        "math": math,
        "re": re,
        "shutil": shutil,
        "np": np,
        "Any": Any,
        "Dict": Dict,
        "List": List,
        "Optional": Optional,
        "Tuple": Tuple,
        "NumpyJSONEncoder": json.JSONEncoder,
        "GeoPoint": lambda **kw: NS(**kw),
        "messagebox": NS(showerror=Mock(), showwarning=Mock(), askyesno=Mock(return_value=False)),
    }
    exec(
        compile(ast.Module(body=[storage_cls], type_ignores=[]), "project_storage.py", "exec"),
        ns,
    )
    storage = ns["ProjectStorageService"]
    names = {
        "_get_project_file_path",
        "save_project_state",
        "load_project_from_file",
        "load_file",
        "_reset_all_caches_for_new_project",
        "_execute_delayed_auto_save",
    }
    tree = ast.parse(SOURCE.read_text(encoding="utf-8-sig"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VolumeApp")
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name in names]
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), "exec"), ns)

    app_cls = type("App", (), {n: ns[n] for n in names})
    a = app_cls()
    a._current_project_dir = str(folder)
    a._current_project_file_path = str(custom)
    a._current_file_path = str(source)
    a._auto_save_timer = None
    a._auto_save_dirty = False
    a._column_mapping = None
    a.points = [_pt(99.0)]
    a.boundary_indices = []
    a._tin_excluded = set()
    a._tin_simplices = None
    a._tin_custom_simplices = None
    a._selected_points = set()
    a._undo_stack = []
    a._is_two_surfaces = lambda: False
    a._strip_date_from_folder_name = storage.strip_date_from_folder_name
    for n in (
        "after_cancel",
        "_invalidate_boundary_cache",
        "_save_last_active_project_name",
        "_update_all_views",
        "_auto_classify_initial",
        "_select_tab",
    ):
        setattr(a, n, Mock())
    a.lbl_file_info = NS(configure=Mock())
    return a, ns, folder, source, custom, other, _pt


def test_dirty_switch_to_other_volproj_in_same_folder(tmp_path):
    import json

    a, _ns, folder, _source, custom, other, _pt = _make_same_folder_two_projects_app(tmp_path)
    a._auto_save_dirty = True

    assert a.load_project_from_file(str(other)) is True
    assert json.loads(custom.read_text("utf-8"))["points"][0]["h"] == 99.0
    assert a.points[0].h == 20.0
    assert a._current_project_file_path == str(other)
    assert not (folder / "A.volproj").exists()


def test_source_selection_reloads_active_noncanonical_without_fork(tmp_path):
    import json

    a, ns, folder, source, custom, _other, _pt = _make_same_folder_two_projects_app(tmp_path)
    a._auto_save_dirty = True

    with patch.dict(ns, load_points_from_file=lambda *_a, **_k: [_pt(1.0)]):
        assert a.load_file(str(source)) is True

    assert a.points[0].h == 99.0
    assert json.loads(custom.read_text("utf-8"))["points"][0]["h"] == 99.0
    assert a._current_project_file_path == str(custom)
    assert not (folder / "A.volproj").exists()


def test_explicit_remap_same_source_keeps_active_noncanonical_project(tmp_path):
    import json

    a, ns, folder, source, custom, _other, _pt = _make_same_folder_two_projects_app(tmp_path)
    a._auto_save_dirty = True

    with patch.dict(ns, load_points_from_file=lambda *_a, **_k: [_pt(1.0)]):
        assert a.load_file(str(source), column_mapping={"x": 1, "y": 2, "z": 3}) is True

    assert a.points[0].h == 1.0
    assert a._current_project_file_path == str(custom)
    assert json.loads(custom.read_text("utf-8"))["points"][0]["h"] == 1.0
    assert json.loads((Path(str(custom) + ".bak")).read_text("utf-8"))["points"][0]["h"] == 99.0
    assert not (folder / "A.volproj").exists()


def test_backup_only_source_selection_keeps_active_project(tmp_path):
    import json

    a, ns, folder, source, custom, _other, _pt = _make_same_folder_two_projects_app(tmp_path)
    bak = Path(str(custom) + ".bak")
    bak.write_text(custom.read_text("utf-8"), encoding="utf-8")
    custom.unlink()
    a._auto_save_dirty = False
    # Update backup height to 99 so we verify recovery comes from .bak, not CSV (h=1).
    payload = json.loads(bak.read_text("utf-8"))
    payload["points"][0]["h"] = 99.0
    bak.write_text(json.dumps(payload), encoding="utf-8")

    with patch.dict(ns, load_points_from_file=lambda *_a, **_k: [_pt(1.0)]):
        assert a.load_file(str(source)) is True

    assert a.points[0].h == 99.0
    assert a._current_project_file_path == str(custom)
    assert not (folder / "A.volproj").exists()


def test_backup_only_remap_does_not_overwrite_canonical_project(tmp_path):
    import json

    a, ns, folder, source, custom, _other, _pt = _make_same_folder_two_projects_app(tmp_path)
    bak = Path(str(custom) + ".bak")
    payload = json.loads(custom.read_text("utf-8"))
    payload["points"][0]["h"] = 99.0
    bak.write_text(json.dumps(payload), encoding="utf-8")
    custom.unlink()

    canonical = folder / "A.volproj"
    canonical_payload = json.loads(bak.read_text("utf-8"))
    canonical_payload["points"][0]["h"] = 20.0
    canonical.write_text(json.dumps(canonical_payload), encoding="utf-8")

    with patch.dict(ns, load_points_from_file=lambda *_a, **_k: [_pt(1.0)]):
        assert a.load_file(str(source), column_mapping={"x": 1, "y": 2, "z": 3}) is True

    assert json.loads(canonical.read_text("utf-8"))["points"][0]["h"] == 20.0
    assert a._current_project_file_path == str(custom)
    assert json.loads(custom.read_text("utf-8"))["points"][0]["h"] == 1.0
    assert json.loads(bak.read_text("utf-8"))["points"][0]["h"] == 99.0


def test_remap_final_save_failure_reports_error_and_returns_false(tmp_path):
    import json

    a, ns, _folder, source, custom, _other, _pt = _make_same_folder_two_projects_app(tmp_path)
    bak = Path(str(custom) + ".bak")
    payload = json.loads(custom.read_text("utf-8"))
    payload["points"][0]["h"] = 99.0
    bak.write_text(json.dumps(payload), encoding="utf-8")
    bak_bytes = bak.read_bytes()
    custom.unlink()

    with patch.dict(ns, load_points_from_file=lambda *_a, **_k: [_pt(50.0)]):
        with patch.object(os, "replace", side_effect=PermissionError("injected denial")):
            returned = a.load_file(str(source), column_mapping={"x": 1, "y": 2, "z": 3})

    assert returned is False
    assert a._auto_save_dirty is True
    assert not custom.exists()
    assert not Path(str(custom) + ".tmp").exists()
    assert bak.read_bytes() == bak_bytes
    assert a.points[0].h == 50.0
    assert ns["messagebox"].showerror.call_count == 1

    # Explicit retry persists the remapped points and clears dirty flag.
    assert a.save_project_state(str(source)) is True
    assert a._auto_save_dirty is False
    assert json.loads(custom.read_text("utf-8"))["points"][0]["h"] == 50.0


def test_separate_import_transient_save_failure_preserves_both_surfaces(tmp_path):
    import json
    import re
    import shutil
    from datetime import datetime
    from typing import Any, Dict, List, Optional, Tuple

    projects = tmp_path / "Projects"
    projects.mkdir()
    top = tmp_path / "top.csv"
    bot = tmp_path / "bot.csv"
    for path, prefix, h in ((top, "T", 50), (bot, "B", 10)):
        path.write_text(
            "".join(f"{prefix}{i} {439000+i} {2281000+i%2} {h}\n" for i in range(3)),
            encoding="utf-8",
        )

    parser_mod = type(sys)("audit_geo_parser_r7")
    exec(
        compile((V1_DIR / "geo_parser.py").read_text("utf-8-sig"), "geo_parser.py", "exec"),
        parser_mod.__dict__,
    )
    ns = {
        "os": os,
        "sys": sys,
        "glob": glob,
        "json": json,
        "math": math,
        "re": re,
        "shutil": shutil,
        "datetime": datetime,
        "Any": Any,
        "Dict": Dict,
        "List": List,
        "Optional": Optional,
        "Tuple": Tuple,
        "NumpyJSONEncoder": json.JSONEncoder,
        "GeoPoint": parser_mod.GeoPoint,
        "load_points_from_file": parser_mod.load_points_from_file,
        "messagebox": Mock(),
        "filedialog": Mock(),
        "get_projects_dir": lambda: str(projects),
    }
    storage_tree = ast.parse((V1_DIR / "project_storage.py").read_text("utf-8-sig"))
    storage_cls = next(
        n
        for n in storage_tree.body
        if isinstance(n, ast.ClassDef) and n.name == "ProjectStorageService"
    )
    exec(
        compile(ast.Module(body=[storage_cls], type_ignores=[]), "project_storage.py", "exec"),
        ns,
    )
    storage = ns["ProjectStorageService"]
    names = {
        "load_file",
        "load_project_from_file",
        "load_project_from_folder",
        "_open_separate_files_dialog",
        "_scan_saved_projects",
        "_on_cbo_project_selected",
        "_update_files_combobox_for_project",
        "_reset_all_caches_for_new_project",
        "_get_project_file_path",
        "_strip_date_from_folder_name",
        "save_project_state",
        "_file_has_data_lines",
    }
    tree = ast.parse(SOURCE.read_text("utf-8-sig"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "VolumeApp")
    methods = [n for n in cls.body if getattr(n, "name", "") in names]
    exec(compile(ast.Module(body=methods, type_ignores=[]), str(SOURCE), "exec"), ns)

    class _Widget:
        def __init__(self):
            self.value = ""

        def configure(self, **_kw):
            pass

        def get(self):
            return self.value

        def set(self, value):
            self.value = value

    app_cls = type("App", (), {n: ns[n] for n in names})
    a = app_cls()
    a.points = []
    a.boundary_indices = []
    a._selected_points = set()
    a._undo_stack = []
    a._column_mapping = None
    a._current_file_path = None
    a._current_project_dir = None
    a._auto_save_timer = None
    a._invalidate_boundary_cache = Mock()
    a._reset_all_caches_for_new_project()
    a._is_separate_surfaces = False
    a._is_two_surfaces = lambda: a._is_separate_surfaces
    a.lbl_file_info = _Widget()
    a.cbo_projects = _Widget()
    a.cbo_files = _Widget()
    a._update_all_views = Mock()
    a._auto_classify_initial = Mock()
    a._save_last_active_project_name = Mock()
    a._select_tab = Mock()
    a.TAB_2D = "2D"
    a.wait_window = Mock()
    a._get_last_active_project_name = lambda: ""
    a._create_project_folder = lambda name: storage.create_project_folder(str(projects), name)
    queue = []
    a.after = lambda delay, fn: queue.append((delay, fn))
    ns["filedialog"].askopenfilename.side_effect = [str(top), str(bot)]

    real_replace = os.replace
    attempts = []

    def _fail_first_commit(src, dst):
        if str(dst).endswith(".volproj"):
            attempts.append(str(dst))
            if len(attempts) == 1:
                raise PermissionError("transient failure")
        return real_replace(src, dst)

    with patch.object(os, "replace", side_effect=_fail_first_commit):
        a._open_separate_files_dialog()
        assert len(a.points) == 6
        assert a._is_separate_surfaces is True
        assert a._auto_save_dirty is True
        assert ns["messagebox"].showerror.call_count == 1
        # No delayed auto-load callback may be queued after failed save.
        assert [fn for delay, fn in queue if delay == 50] == []

        # Direct retry via load_file on first source CSV must also flush & keep all 6 points.
        proj_top = Path(a._current_project_dir) / "top.csv"
        assert a.load_file(str(proj_top)) is True
        assert len(a.points) == 6
        assert a._is_separate_surfaces is True
        assert a._auto_save_dirty is False

    primary = Path(a._get_project_file_path(a._current_file_path))
    saved = json.loads(primary.read_text("utf-8"))
    assert len(saved["points"]) == 6
    assert saved["is_separate_surfaces"] is True


def test_startup_callback_ignores_stale_event_after_user_switch(tmp_path):
    projects = tmp_path / "Projects"
    (projects / "A").mkdir(parents=True)
    env = _load_volume_app_methods(
        {"_scan_saved_projects"},
        extra_env={"get_projects_dir": lambda: str(projects)},
    )
    scan = env["_scan_saved_projects"]
    state = NS(val="")
    d = NS(
        cbo_projects=NS(get=lambda: state.val, set=lambda v: setattr(state, "val", v), configure=Mock()),
        _project_folders={},
        _auto_save_dirty=False,
        _current_file_path=None,
        _get_last_active_project_name=lambda: "A",
        _update_files_combobox_for_project=Mock(),
        _on_cbo_project_selected=Mock(),
        after=Mock(return_value="startup-tid"),
    )
    scan(d)
    d.after.assert_called_once()
    callback = d.after.call_args.args[1]

    # Case 1: user switches before callback runs.
    state.val = "B"
    d._current_file_path = "B.txt"
    d._auto_save_dirty = True
    callback()
    d._on_cbo_project_selected.assert_not_called()

    # Case 2: fresh startup with no user change DOES auto-load A.
    state.val = ""
    d._current_file_path = None
    d._auto_save_dirty = False
    d.after.reset_mock()
    scan(d)
    callback2 = d.after.call_args.args[1]
    callback2()
    d._on_cbo_project_selected.assert_called_once_with("A")

    # Case 3: generation bump alone cancels an earlier queued callback even if active path is still None.
    state.val = ""
    d._on_cbo_project_selected.reset_mock()
    d.after.reset_mock()
    scan(d)
    stale_cb = d.after.call_args.args[1]
    d._startup_selection_gen += 1
    stale_cb()
    d._on_cbo_project_selected.assert_not_called()






