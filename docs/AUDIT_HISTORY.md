# Audit History — GeoVolume Pro `v1`

Full pre-audit backup of `v1/`: `C:\Dev\geofiles\GeoVolumePro\_backups\GeoVolumePro_v1_full_backup_20261224_112253.zip` (1,582 files, 162.26 MB, CRC-verified via `testzip()`).

Reviewer: OpenAI Dot via Google Drive (`AGY_ACCOUNT=nielsfavreulow@gmail.com`) and local Codex CLI (`run_codex_review.ps1`). Local changes applied to `v1/` only (`v2/` untouched per user request; sync core fixes to `v2/` later per `PROJECT_RULES.md`).

## Chunk 1: `geovolume-v1-core`

| Round | Run ID | Verdict | P0 / P1 / P2 | Notes |
|---:|---|---|---|---|
| 1 | `gd-cf9ba193a340` | `CHANGES_REQUESTED` | 3 / 7 / 1 | Fixed single-surface fill/cut overwrite, disjoint surface silent extrapolation (`allow_extrapolation=False` default), delimiter/decimal comma & empty column parsing, local-origin shoelace, strict NaN/Inf rejection (incl. auto-detect line reject), strict CP1251 fallback, atomic save preserving primary, JSON `dict` type check, DXF `bottom_layers` filter, atomic temp ZIP packaging. |
| 2 | `gd-072f3f36bf8c` | `CHANGES_REQUESTED` | 3 / 2 / 1 | 13/13 R1 passed. Fixed touching-edge strict overlap via `_strict_inside_hull_mask` + cell-centered grid, strict overlap in `calculate_with_custom_tin`, signed `dh` integration for independent `auto` cut/fill, TSV leading empty ID (`rstrip('\r\n')`), numeric ID excluded as missing H, valid-primary check before `.bak` overwrite, non-dir ZIP file check. |
| 3 | `gd-5c7d49efdf12` | `CHANGES_REQUESTED` | 2 / 4 / 1 | 21/21 R1-2 passed. Fixed anisotropic `dx/dy` in `calculate_grid_surface_area_3d` and DXF cell volumes (`cell_area`), fail-closed `LinearTriInterpolator` error in custom TIN, consistent overlap 3D area (`full_tin_area_3d` separated), narrow-overlap diagnostic (`_convex_hull_overlap_area_2d`), `.bak` fallback on primary read `PermissionError`/`OSError`, required `GeoVolumePro/GeoVolumePro.exe` check in `dist_packager.py`. |
| 4 | `gd-d8ff0d80dd3d` | `CHANGES_REQUESTED` | 2 / 1 / 1 | 29/29 R1-3 passed. Fixed stitched `cut` sign in DXF export (`stitching` exported), disabled `NearestNDInterpolator` node fallback outside strict coverage, intersected overlap diagnostic with working boundary. |
| 5 | `gd-90ea57d860d9` | `CHANGES_REQUESTED` | 2 / 1 / 1 | 34/34 R1-4 passed. Fixed coarse cartogram cell volume drop in DXF (check fine grid before center proximity), disabled node fallback for `custom_tin`/`has_excluded_triangles`, added `_is_convex_polygon_2d()` guard for concave boundary overlap diagnostic. |
| 6 | `gd-4252b598d67d` | `CHANGES_REQUESTED` | **0 / 1 / 1** | 38/38 R1-5 + 4/5 R6 passed (all `P0` closed). Remaining `P1`: self-intersecting work boundary validation (`validate_simple_polygon_2d`). |
| 7 | `gd-90e2a8481210` | `NEEDS_HOST_TESTS` | 0 / 0 / 1 | `P1` fixed (`validate_simple_polygon_2d` in both APIs). 50/50 independent checks PASS (43 prev + 7 new). Generated `host-tests/test_host.py`. |
| 8 | `gd-437859005b85` | **`PASS`** | **0 / 0 / 1** | Zero code changes since R7. Windows 11 / Python 3.14.5 host evidence verified: `H00` 50/50 PASS, `H01` PASS (`0.036s`), `H02` PASS (`0.007s`), `H03` PASS (`0.034s`), `CLEANUP` PASS. |

## Chunk 2: `geovolume-v1-dialogs`

| Round | Run ID | Verdict | P0 / P1 / P2 | Notes |
|---:|---|---|---|---|
| 1 | `gd-e9230cc2ab7d` | `CHANGES_REQUESTED` | 2 / 9 / 2 | Fixed `CoordinateRemapDialog` shared `read_text_auto_encoding` + `_split_survey_line` + strict col validation, DXF overwrite confirm + `_atomic_save_dxf` (all 6 saveas sites), finite validation + readonly `surface_type`, DXF duplicate layer & missing boundary checks, strict export step/height, `PlainOffsetFormatter` `_locs`/`locs` compat (3.10+3.11), `TINTableDialog` index validation & callback-before-commit, `FullScreen3DViewer` empty-grid guard + `destroy()` cleanup, `ToolTip` `<Destroy>` binding, `calc_3d_stride` `target_dim` validation, stale version test (`1.1.0`). |
| 2 | `gd-ff67c5d21a8a` | `CHANGES_REQUESTED` | 0 / 5 / 0 | Both `P0` & both `P2` closed; 24/24 R1 + 3/8 R2 passed. Fixed `DxfImportDialog` readonly + dual-surface completeness, `estimate_cartogram_grid_size` guard (dialog + backend), `TINTableDialog._parse_valid_simplex`, `app._toggle_tin_simplex() is False` handling, `FullScreen3DViewer` 2D/TIN shape validation. |
| 3 | `gd-dd529ddc66c0` | `CHANGES_REQUESTED` | 0 / 1 / 0 | 32/32 R1+R2 + 4/5 R3 passed. Fixed `DxfImportDialog` prefix sentinel collision via `_make_option_map()` + exact equality fallback. |
| 4 | `gd-116acf90edf6` | `NEEDS_HOST_TESTS` | 0 / 0 / 0 | `P1-01` closed (`_make_option_map()` + exact sentinel fallback). 38/38 independent checks PASS. Generated `host-tests/test_host.py`. |
| 5 | `gd-0ce5d8b80bbe` | `CHANGES_REQUESTED` | 0 / 1 / 0 | Native Windows raw run: 6/7 PASS (`H01` caught CTk 6.0.0 `ScalingTracker` timer on bare `tk.Tk()`). Adapted run (with root `CTkFrame`): 7/7 PASS. Dot requested real `VolumeApp` lifecycle proof. |
| 6 | `gd-bb9df6028a7b` | **`PASS`** | **0 / 0 / 0** | Zero code changes since R4. Verified `main-lifecycle-excerpt.txt` + live native `H01` on real `VolumeApp()` (`scaling_patched: true`, `scaling_tracker_windows: ["VolumeApp"]`, `tcl_errors: []`). |

## Chunk 3: `interactive_app.py` (split into focused logic slices)

### `geovolume-v1-app-io` (project IO, migration, save/load, delete, DXF/file import, `_on_closing`)

| Round | Reviewer / Run ID | Verdict | P0 / P1 / P2 | Notes |
|---:|---|---|---|---|
| 1 | Dot `gd-e9ddbf6ca408` | `CHANGES_REQUESTED` | 4 / 5 / 2 | Transactional switch/import, autosave flush on switch & safe close, separate-surfaces collision/copy guard, strict `.volproj` schema validation, legacy migration grouping, verified deletion, backup-only folder recovery, remap return check, safe DnD parsing, atomic config write, cancel all timers on close. |
| 2 | CLI `8edf2309bbac` | `CHANGES_REQUESTED` | 2 / 1 / 0 | Added `_auto_save_dirty` across failed flushes/retries/`_execute_delayed_auto_save`, extracted `_parse_payload()` + re-read after flush for same-project reload, fixed `_on_cbo_project_selected` to update `cbo_files` only on success and restore `cbo_projects` on failure. |
| 3 | CLI | `CHANGES_REQUESTED` | 1 / 1 / 0 | Added `_current_project_file_path` so non-canonical `.volproj` saves & reloads hit the exact same file; enabled empty-project save after deleting the last point (keeping `.bak` and blocking empty unedited creation). |
| 4 | CLI | `CHANGES_REQUESTED` | 0 / 2 / 0 | Restricted folder-match fallback when active/saved `.volproj` is known; `load_file()` now checks active non-canonical `.volproj` first and preserves `_current_project_file_path` on explicit same-source remap. |
| 5 | CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | Extended `load_file()` active/canonical/remap existence checks to include backup-only `.volproj.bak`. |
| 6 | CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | Checked final `save_project_state()` return/exceptions across `load_file()`, `_import_dxf_file()`, `_open_separate_files_dialog()`; set `_auto_save_dirty = True`, show error, return `save_ok is not False`. |
| 7 | CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | Guarded `_scan_saved_projects(auto_select=...)` against replacing active/dirty projects, called `auto_select=False` in `_open_separate_files_dialog()`, and delegated `load_file()` to freshly flushed same-folder `.volproj` when `column_mapping is None`. |
| 8 | Dot `gd-2e216d9cbed3` | `CHANGES_REQUESTED` | 0 / 1 / 0 | 26/27 PASS (all 23 R1 + 3/4 new). Remaining `P1-01`: queued 50 ms startup callback did not re-check state at execution time. Fixed with `_startup_auto_load_timer` + `_startup_selection_gen` guard across `_scan_saved_projects`, `_on_cbo_project_selected`, `_reset_all_caches_for_new_project`, and `_on_closing`. |
| 9 | Dot `gd-0b335ed1162f` | `NEEDS_HOST_TESTS` | 0 / 0 / 0 | `P1-01` closed; 30/30 independent checks PASS (23 R1 + 4 R8 + 3 R9). Generated `host-tests/test_host.py` (H00–H05). |
| 10 | Dot `gd-2024139f0b0f` | **`PASS`** | **0 / 0 / 0** | Zero code changes since R9 (`interactive_app.py` SHA-256 `B846CCCA3C955E2C22DC3190E63945B888B39AB21EE3777756FA93125ECE6AE8`). Windows 11 / Python 3.14.5 / Tk 8.6 host tests verified verbatim (no adaptations, exit `0`): `H00` 30/30 PASS, `H01`–`H05` PASS (`0.354s`, `0.029s`, `0.017s`, `0.006s`, `0.002s`), cleanup clean. |

### `geovolume-v1-app-calc` (calculation, classification, two-surface shifted faces, TIN, contours, DXF export)

| Round | Reviewer / Run ID | Verdict | P0 / P1 / P2 | Notes |
|---:|---|---|---|---|
| 1 | Dot `gd-e34abfae29e3` | `CHANGES_REQUESTED` | 2 / 10 / 0 | Fixed stale `calc_results` on failed recalc, missing/degenerate independent surface check, removed nonexistent `_rebuild_tin()`, strict boundary validation inside `try/except`, local `cKDTree` pair classification, revision-aware contour cache + auto-boundary grid, shared `cbo_contour_step`, active `_tin_simplices` (excl. filtered) + `export_tin_dxf` flipped diagonal support, clear stale TIN on early returns, `_tin_custom_surface` scoping, atomic `.tmp`+`os.replace` reports & PNG. |
| 2 | Dot `gd-7b67275b5236` | `CHANGES_REQUESTED` | 1 / 4 / 0 | 20/20 R1 closed. Fixed synchronous `calc_results = None` in `_invalidate_boundary_cache()` (all 21 mutation sites) + auto-hull scheduling in `_edit_selected_point_dialog`, empty explicit TIN rejection in `export_tin_dxf`, stale diff/3D PNG blocking in `_save_tab_image`, per-surface canonical `_tin_excluded_by_surface`, local least-squares plane fitting for unpaired sloping-slab points. |
| 3 | Dot `gd-64abc0576528` | `CHANGES_REQUESTED` | 0 / 4 / 0 | 28/28 R1-2 closed. Fixed `_execute_delayed_boundary_calc()` auto-hull predicate + cancel `_boundary_calc_timer` on project reset, synchronous `"=== РАСЧЁТ УСТАРЕЛ ==="` status in `txt_results`, canonical exclusion remap on every rebuild, `_tin_excluded_by_surface = {}` cleared at all 9 `_tin_excluded.clear()` sites. |
| 4 | Dot `gd-04cd2694f058` | `CHANGES_REQUESTED` | 1 / 2 / 0 | 33/33 R1-3 closed. Added `_invalidate_calc_results()` across TIN toggle/reset/table/flip/auto-opt (+ persist on table callback), canonical `_tin_selected_idx` remap on reorder, `_tin_active_surface = None` on project reset + `has_prev_mesh` guard in `_redraw_tin()`. |
| 5 | Dot `gd-18de2104d1ae` | `CHANGES_REQUESTED` | 1 / 0 / 0 | 37/37 R1-4 closed (39/41 PASS). Fixed `_undo_last_action()` (`tin_flip` / `auto_flip_group`) to call `_invalidate_calc_results()` and schedule recalculation. |
| 6 | Dot `gd-62730f54376a` | `NEEDS_HOST_TESTS` | 0 / 0 / 0 | 41/41 independent checks PASS. Generated `host-tests/test_host.py` (H00–H05). |
| 7 | Dot `gd-d1fe1ad06568` | **`PASS`** | **0 / 0 / 0** | Zero code changes since R6 (`interactive_app.py` SHA-256 `23FC2BFDE5826DD9CFDABE797C51B0C688B36A8E15CD3709B741274378006058`, `dxf_exporter.py` SHA-256 `267A8CAD99F6A385D57C01857B3F6DED1A84670FCB8F21E54D452DAA997573E0`). Windows 11 / Python 3.14.5 / Tk `8.6.15` / CTk `6.0.0` host tests verified verbatim (no adaptations, exit `0`): `H00` 41/41 PASS, `H01`–`H05` PASS. |

### `geovolume-v1-app-edit` (Chunk 3C — interactive editing, undo/redo, boundary/contour drag, box selection, point CRUD)

| Round | Reviewer / Run ID | Verdict | P0 / P1 / P2 | Notes |
|---:|---|---|---|---|
| 1 | Local Codex CLI | `CHANGES_REQUESTED` | 0 / 6 / 0 | Fixed deletion Undo/selection remapping (`_remap_after_point_deletions`), `boundary_indices` order restoration on Undo, spatial-cache invalidation on coordinate edit, quick-add invalidation & two-surfaces recalc, box-select `None`/non-finite guards, and contour-drag simple-polygon validation (`_validate_boundary_candidate` -> `validate_simple_polygon_2d`). Added `tests/test_app_edit_regression.py` (266/266 `v1` pytest PASS). |
| 2 | Local Codex CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | 7/9 passed. Remaining `P1`: cross-epoch `_rp()` shift reordered historical boundary vertices after deletion. Fixed by storing per-action `old_boundary` snapshots across all boundary-mutating undo actions (`boundary_insert`, `boundary_replace`, `boundary_add`, `boundary_remove`, `batch_assign`). |
| 3 | Local Codex CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | 5/7 passed. Remaining `P1`: deleting one participant of `boundary_replace` dropped the entire entry. Fixed by keeping the surviving participant (`o` or `n` set to `None`) and guarding `_ri(None)`. |
| 4 | Local Codex CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | 7/10 passed (R3 `P1` closed). Remaining `P1`: dialog/table/add-point boundary mutations bypassed `_undo_stack`. Fixed by pushing `assign` (with `old_boundary`) in `_edit_selected_point_dialog()` and `_toggle_selected_point_type()`, and clearing `_undo_stack` on adding a `boundary` point (`_add_point_dialog`, quick-add), `_auto_split_by_height()`, and `_on_mode_change("auto_hull")`. |
| 5 | Local Codex CLI | `CHANGES_REQUESTED` | 0 / 1 / 0 | 7/9 passed (R4 `P1` closed). Remaining `P1`: `_undo_last_action()` and `_assign_point_surface()` did not schedule recalc in two-surfaces mode without a boundary contour. Fixed with safe `is_two` check across all recalc triggers in `_undo_last_action()` and `_assign_point_surface()`. |
| 6 | Local Codex CLI | `NEEDS_HOST_TESTS` | 0 / 0 / 0 | 8/8 independent checks PASS (`interactive_app.py` SHA-256 `2476E2F010B964FE858E13834B7235D901C5424BE8BF19E89C96C165CE006DB3`). Generated `host-tests/`. Windows 11 / Python 3.14.5 host run: **9/9 automated PASS** (7 verbatim + 2 harness-adapted: `acl_save` `-ExecutionPolicy Bypass`, `pending_close` `os._exit(0)` capture) and **7/7 real-GUI programmatic UI scenarios PASS** (`run_ui_checks.py`). |
| 7 | Local Codex CLI | **`PASS`** | **0 / 0 / 0** | Zero code changes since R6. Evidence verified (`12/12` audit checks PASS + `8/8` R6 AST regressions re-run). Host verified on Windows 11 / Python 3.14.5 / Tk `8.6.15` / CTk `6.0.0`: 9/9 automated PASS (7 verbatim + 2 harness-adapted) & 7/7 real-GUI programmatic scenarios PASS. |

## Audit Closeout Summary (All 5 Chunks `PASS`)
- `geovolume-v1-core` — **PASS (R8, Dot)** (`p0=0, p1=0, p2=1` demo `Projects/` reminder)
- `geovolume-v1-dialogs` — **PASS (R6, Dot)** (`p0=0, p1=0, p2=0`)
- `geovolume-v1-app-io` — **PASS (R10, Dot)** (`p0=0, p1=0, p2=0`)
- `geovolume-v1-app-calc` — **PASS (R7, Dot)** (`p0=0, p1=0, p2=0`)
- `geovolume-v1-app-edit` — **PASS (R7, local Codex CLI)** (`p0=0, p1=0, p2=0`)

Final full `v1/` suite: `273 passed, 5 skipped, 0 failed` (`15.23s`, `ezdxf` NumPy 2.5 deprecation warnings only).

## Owner Decisions Confirmed
- `v1/Projects/` bundling in `VolumeCalculator.spec` (`P2`): intentional demo example projects — keep bundled.
- Shifted faces on real surveys (`Фундамент 4.txt`, ~2-4 cm offset, `overlap_ratio = 0.8805`): handle explicit edge-extrapolation transparency in the GUI chunk (`interactive_app.py`) while keeping `VolumeCalculator(allow_extrapolation=False)` strict by default.

## Follow-Ups Completed (2026-12-25)
1. **Slack test DPAPI secret cleared:** `slack_notify_test.ps1 -Action Clear` (`removed: true`).
2. **`v1/.git` worktree pointer repaired:** `git -C v2 worktree repair v1` (`v1` `[v1.x]` and `v2` `[v2-local]` both active; junction `C:\Dev\geofiles` intact).
3. **`v2/` pre-sync backup:** `_backups\GeoVolumePro_v2_pre_sync_backup_20261225_062603.zip` (71 files, 133.21 MB, CRC-verified).
4. **`v2/` core sync (byte-for-byte from `v1`):** `dist_packager.py`, `project_storage.py`, `geo_parser.py`, `dxf_importer.py`, `dxf_exporter.py`, `volume_engine.py` (`spatial_index.py` already identical), plus 5 core test files + `test_app_edit_regression.py`.
5. **`v2/interactive_app.py` logic port & Dot audit (`geovolume-v2-sync`):**
   - R1 (`gd-b4a167a403cd`): `CHANGES_REQUESTED` (`p0=2, p1=3, p2=0`). Fixed missing/degenerate second independent surface check (`P0-1`), TIN invalidation across all 6 TIN paths (`P0-2`), unified `calculate_volume()` `_fail()` early-exit contract (`P1-1`), `_validate_boundary_candidate()` for `N >= 2` in `_insert_point_into_boundary()` & `_handle_point_click()` (`P1-2`), and `cKDTree` vertical-pair + plane-fit classification in `_auto_split_by_height()` (`P1-3`).
   - Re-verified locally: Dot R1 `tests/test_audit.py` **16/16 OK**, 9 `v2/` suites **150 passed** (`test_undo_boundary_replace_and_add_snapshots_after_delete` updated to valid non-crossing 5th point `(-2, 2)`).
   - R2 (`gd-dbb6ed08583b`): `CHANGES_REQUESTED` (`p0=1, p1=2, p2=0`; all 5 R1 fixes verified 16/16 PASS). Fixed active-TIN silent fallback to `calc.calculate()` (`P0-1`, now fail-closed), candidate contour validation with `coord_overrides` across `_edit_selected_point_dialog()`, `_add_point_dialog()`, quick-add, and `_toggle_selected_point_type()` (`P1-1`), and preserving valid explicit `top`/`bottom` labels when vertical pairs are absent in `_auto_split_by_height()` (`P1-2`).
   - Re-verified locally: Dot R1+R2 **25/25 OK** (`0.246s`), 9 `v2/` suites **150 passed** (`7.23s`; updated `F` in `test_undo_consistency_with_dialog_add_edit_and_table_toggle` from `(6,6)` foldback to `(6,0)`).
   - R3 (`gd-28863ea6e173`): `CHANGES_REQUESTED` (`p0=0, p1=2, p2=0`; 25/25 R1+R2 passed). Fixed all 6 vertex-removal routes (`edit`, `toggle`, `click`, `assign`, `delete`, `table_delete`) so no degenerate `>= 3` remaining contour can be persisted (`P1-1`), and made `_auto_split_by_height()` a true no-op when preserving explicit `top`/`bottom` labels (`P1-2`).
   - Re-verified locally: Dot R1+R2+R3 **35/35 OK** (`0.270s`), 9 `v2/` suites **150 passed** (`7.40s`).
   - R4 (`gd-60065bf2e7de`): `CHANGES_REQUESTED` (`p0=0, p1=1, p2=0`; 39/40 passed, R3 `P1-1` closed). Made `_auto_split_by_height()` strictly idempotent in both branches (comparing `(old_is_sep, old_labels)` vs `(new_is_sep, new_labels)` before any mutation/invalidation).
   - Re-verified locally: Dot R1–R4 **40/40 OK** (`0.277s`), 9 `v2/` suites **150 passed** (`7.50s`).
   - R5 (`gd-28176105a4e2`): `CHANGES_REQUESTED` (`p0=0, p1=1, p2=0`; 45/48 passed, R4 `P1-1` closed). Fixed `CompatTreeview` centralized `_row_iids`/`_iid_to_row` contract (`insert`/`get_children`/`selection`/`selection_set`/`item`/`see`/`delete`), preserving sparse triangle `iid`s and handling stubs cleanly.
   - Re-verified locally: Dot R1–R5 **48/48 OK** (`0.286s`), real PySide6 `CompatTreeview` sparse-`iid` smoke PASS, Qt6 `TINTableDialog` smoke **2/2 passed**, 9 `v2/` suites **150 passed** (`7.26s`).
   - R6 (`gd-cedb79def2f7`): `CHANGES_REQUESTED` (`p0=0, p1=2, p2=0`; 51/54 passed, R5 original scenarios closed). Removed positional fallback for registered rows in `CompatTreeview._resolve_row()` (`P1-1`), and added monotonic `_next_auto_id` skipping collisions across subset delete & mixed explicit `row_<k>` (`P1-2`).
   - Re-verified locally: Dot R1–R6 **54/54 OK** (`0.296s`), real PySide6 `CompatTreeview` negative+positive smoke PASS, 9 `v2/` suites **150 passed** (`7.45s`).
   - R7 (`gd-da01e3737b98`): `NEEDS_HOST_TESTS` (`p0=0, p1=0, p2=0`; **58/58 PASS**). Generated `host-tests/test_native_qt6.py`. Executed verbatim on Windows 11 / Python 3.14.5 / PySide6 / QFluentWidgets: **`7/7 PASS`, exit `0`** (`H00_REGRESSION`..`H06_NATIVE_AUTOSPLIT`).
   - R8 (`gd-167c27f9df55`): **`PASS`** (`p0=0, p1=0, p2=0`, `host_tests: "verified"`). Zero code changes since R7; native Qt6 host evidence (`qt6_native_results.json`, `7/7 PASS`, exit `0`) and source SHA-256 hashes verified.
6. **Remaining separate scope (not modified in this sync):** `v2/ui_dialogs.py` (`PySide6`/`QFluentWidgets`), unchanged `v2/interactive_app.py` project IO/startup/close paths, and pre-existing `v2/tests/test_window_controls.py::test_txt_report_button_and_custom_save` label mismatch (`'TXT Отчет'` vs `'📄 Текстовый отчет'`).
7. **`v1/` release bumped & built as `v1.1.1` (2026-12-25, PyInstaller `6.21.0`):**
   - Bumped `1.1.0` -> `1.1.1` in `app_utils.py`, `README.md`, `readme.html`, `tests/test_v1_improvements.py`; full `v1/` pytest `273 passed, 5 skipped, 0 failed` (`14.87s`).
   - `v1/dist/GeoVolumePro/GeoVolumePro.exe` (`12.96 MB`, SHA-256 `42C97CBE7A93120828DDFE23B36636783733E8CE7051DD08B6C9F0C064512613`).
   - `v1/dist/GeoVolumePro_v1.1.1_win64.zip` (`66.45 MB`, 1,495 files, CRC OK via `testzip()`, SHA-256 `B4CB247B3AF9F3370935B9D72F01EF016BBF9E59A7092F13A96F29B52D0A61FE`); stale `GeoVolumePro_v1.1.0_win64.zip` removed.
   - Startup smoke test: stayed alive `4.5s` with zero `crash_log.txt`.
