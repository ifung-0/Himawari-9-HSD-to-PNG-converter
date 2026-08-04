# Handoff — Himawari-9 HSD-to-PNG converter task

Date: 2026-08-04 (Hong Kong time)
Continuation of the previous handoff. This file records the NEW work done in this
session and the current state of the project, so the next person can pick up
cleanly.

---

## 0. Update — 2026-08-04 (this session, in progress)

The user asked to:
- finish every item in the focus chain list (plan-mode audit),
- update the version number in the program and in the README,
- do a detailed check on the entire project before committing,
- fix the TUI (was "not working well and looks ugly"),
- update the Windows launcher batch file (`himawari.bat`),
- (install anything if needed — no installs required, all edits are in-repo).

### 0.1 What was fixed in this session (code already on disk)
- **Engine #1** — `checked_flat_map_parameters` now uses
  `flat_map_pixel_budget(config)` (RAM-tiered + explicit `max_flat_map_pixels`
  override) and *coarsens the resolution to fit* via
  `flat_resolution_for_budget` instead of hard-rejecting against
  `MAX_FLAT_MAP_PIXELS = 30_000_000`. The whole RAM-tiered budget (up to
  400 MP for ≥ 16 GiB) is now reachable.
- **Engine #2** — `flat_resolution_for_budget` snaps the coarsened deg/px to
  the nearest named `OUTPUT_QUALITY_LEVELS` preset so
  `output_quality_for_resolution` reports a friendly name (Standard / High /
  Very High / Ultra High / Native 1 km / Native 0.5 km) instead of falling
  back to "Custom" for a 0.005-step mismatch. `output_quality_for_resolution`
  itself now uses a 1e-4 tolerance.
- **Engine #3** — New `flat_map_shape_pixels(...)` returns unrounded floats;
  the budget check uses that, so per-axis `int(round(...))` rounding cannot
  push a budget-exact crop over the cap (was up to ~1.25% per axis).
- **Engine #4** — `_sample_source_tile_bilinear` now clamps the `+1` corner
  neighbour back to `row0`/`col0` at the very last source row/column. The
  1-pixel ring along the disk limb is no longer dropped to NaN, removing a
  thin seam that fell through to the basemap.
- **CLI** (`himawari_cli.py`) — `--quality` argparse now accepts `Custom`
  (the engine's own label). `apply_args_to_config` skips the preset → deg
  override for `Custom`, and the interactive "Output quality" menu now
  offers `Custom` as the first choice. A persisted `output_quality="Custom"`
  GUI setting will now load through the CLI without `argparse: invalid
  choice`.
- **`.gitignore`** — added `out.pgw`, `out.tfw`, `out.jgw`, `out.prj`,
  `out.png.json`, `out.tif.json`, all `*.pgw|*.tfw|*.jgw|*.prj|*.wld`
  sidecars, `*.gif|*.png|*.tif|*.jpg|*.jpeg` raster outputs, `backups/`,
  and `*.part` partial downloads. The previously untracked
  `out.pgw / out.prj / out.png.json` artefacts no longer pollute
  `git status`.
- **Tests** — added 4 new cases in `tests/test_flat_budget.py` covering:
  bilinear edge clamp, `flat_resolution_for_budget` (coarsens + no-op),
  `snapped_quality_resolution_for` (exact, near, none, non-finite), and
  `output_quality_for_resolution` (tolerance + unknown → "Custom").

### 0.2 What is still in progress
The remaining items in the focus chain:
- [ ] TUI rewrite (`himawari_tui.py`) — fix bugs + visual refresh
- [ ] `himawari.bat` launcher menu update (add TUI entry, Python launcher fallback)
- [ ] `py_compile` all four entry points + run `tests/test_flat_budget.py`
- [ ] Bump `APP_VERSION` to **`2026.08.04.00`** (today's calendar day, per user) in
      `himawari_lowram_processor.py` and the 5 README mentions (lines 286, 565,
      568, 663, plus the changelog header at 1128) — add a new
      `### 2026.08.04.00` changelog entry.
- [ ] Detailed pre-commit check (see §0.3).
- [ ] Commit on branch `test-4` (current HEAD `3945ebf`).

### 0.3 Detailed pre-commit check (do NOT skip)
Run this three-step gate before **every** commit on `test-4` or `main`:

```powershell
# 1 — syntax check (catches import-time NameErrors, bad literals)
python -m py_compile himawari_lowram_processor.py
python -m py_compile himawari_lowram_simple.py
python -m py_compile himawari_cli.py
python -m py_compile himawari_tui.py

# 2 — unit tests (budget coarsening, bilinear edge, TUI logic, Simple GUI creation)
python -m pytest tests/test_flat_budget.py tests/test_tui_fixes.py tests/test_simple_gui_creation.py -q
# Must pass 16 + 7 + 3 = 26 tests.

# 3 — entry-point smoke (imports every front-end, instantiates, calls _build_ui,
#     verifies every self.X_var referenced by _read_config is bound)
python scripts/smoke_entry_points.py
# This catches the class of bug where a Tk variable is referenced but never
# defined — py_compile cannot detect this because it only checks syntax, not
# runtime attribute existence.
```

The PowerShell wrapper `scripts\precommit.ps1` runs all three stages and
exits non-zero on any failure.  Use it from VS Code / terminal:

```powershell
.\scripts\precommit.ps1
```

**Never skip the smoke script** (`scripts/smoke_entry_points.py`).  It is the
only automated check that catches Simple-GUI-style runtime `AttributeError`s
before they reach users.

Additional manual checks:
- `git status` — confirm no `out.*` / `cleanup_archive/` / `backups/` /
  `*.pgw` / `*.prj` artefacts left untracked.
- Re-read every new test and the four engine hunks for swallowed exceptions,
  `assert x == y` float comparisons, `pass`-only branches.
- Confirm `himawari.bat` still launches the GUI/Simple-GUI/CLI/TUI paths
  from a fresh `cmd` (no broken quoting on the OneDrive path).

---

## 1. Original task (from the prior HANDOFF)

Finish and polish the "Flat-map resolution & quality" feature set, scan for bugs,
improve the whole program, add/run tests, and update docs. The user then asked to
(resume) and to produce a handoff when done.

---

## 2. What was DONE in THIS session

### A. TUI visual improvements (`himawari_tui.py`)
- Added two new color pairs: `_CP_ACCENT` (yellow, id 11) and `_CP_VALUE`
  (cyan, id 12), both registered in `_init_colors`.
- `_draw_header`: now draws a `─` rule under the title/subtitle so every screen
  feels framed. Return contract (content start Y) is unchanged.
- `_menu`: selected row now gets a full-width highlight fill + `▶` cursor + a
  right-aligned `index/total` counter; separators are drawn as a dim `─` line.
- `_show_help`: drawn inside a `_box` with a centered layout.
- `_settings_screen`: removed the dead `line = ...` variables; non-boolean
  values use `_CP_VALUE`; the selected field's full row is filled; the focused
  field's `help` text is drawn on a separator line with a `[n/N]` counter.
- `_review_screen`: rewritten to group settings under the known screen labels
  ("Source & Output" / "Map & Overlays" / "Processing & Performance") by
  reusing `state.screens[i][1].attr`; booleans are colorized.
- **Bug fixed**: the review-screen bool colorization used
  `val_part.strip() in ("\u25cf ON ", "\u25cb off")`. After `.strip()`, `ON`
  became `"● ON"` which never matched the tuple's first element (which still had
  a trailing space), so ON values were never colored green. Fixed to
  `val_part.strip() in ("\u25cf ON", "\u25cb off")`.

### B. Engine flat-map subsytem completed (`himawari_lowram_processor.py`)
The previous HANDOFF claimed the engine already implemented these, but the
code (git commit `52046f1`) actually did NOT. This session added them:

- **New constants** (near line 195, after `MAX_FLAT_MAP_PIXELS`):
  - `OUTPUT_QUALITY_LEVELS` — preset names + deg/px:
    Standard 0.05, High 0.03, Very High 0.015, Ultra High 0.01,
    Native 1 km (very large) 0.009, Native 0.5 km (extreme, GeoTIFF) 0.005.
  - `CUSTOM_QUALITY_LABEL = "Custom"`.
  - `FLAT_MAP_INTERPOLATION = "bilinear"`.
  - `FLAT_MAP_BUDGET_TIERS` (<4 GiB→30M, <8→80M, <16→200M) and
    `FLAT_MAP_BUDGET_MAX = 400_000_000`.
- **`ProcessorConfig`** gained three fields:
  `output_quality: str = "Standard"`, `max_flat_map_pixels: int = 0`,
  `flat_map_interpolation: str = FLAT_MAP_INTERPOLATION`.
- **New functions** (placed after `checked_flat_map_parameters`):
  - `flat_map_pixel_budget(config)` — explicit `max_flat_map_pixels>0` wins;
    else RAM-tiered; invalid/zero falls back to `MAX_FLAT_MAP_PIXELS`.
  - `flat_resolution_for_budget(min_lat,max_lat,min_lon,max_lon,deg,max_pixels=...)`
    → `(deg, adjusted)` — coarsens by 0.005 steps to fit the budget.
  - `_format_resolution_deg(deg)` → e.g. `0.005`, `0.05` (no trailing zeros).
  - `output_quality_names()`, `output_quality_resolution_deg(name)`,
    `output_quality_for_resolution(deg)` — exact-match round-trip, else "Custom".
- **`sample_source_band_tile`** gained an `interpolation="nearest"` parameter
  (default stays backward-compatible) plus a NaN-aware 2x2 bilinear path
  (`_sample_source_tile_bilinear`, with `_sample_source_tile_nearest` extracted
  and the shared `_source_block_ndarray` helper). NaN neighbours are dropped and
  weights renormalised; all-NaN → NaN. Fixed a `float->int cast` RuntimeWarning
  by substituting `np.where(finite, rows, 0.0)` before the floor cast.

### C. Verification
- All four entry points compile: `py_compile` on
  `himawari_lowram_processor.py`, `himawari_lowram_simple.py`, `himawari_cli.py`,
  `himawari_tui.py` → OK.
- **`tests/test_flat_budget.py`: 10/10 PASS** (the new flat-map budget / quality
  preset / bilinear+nearest sampler tests). ~1.5–5 s.

---

## 3. State / what was NOT fully verified

- Full test suite was NOT run to completion in-session. `test_processor.py` and
  `test_true_color_quality.py` are heavy (they drive the real render pipeline /
  downloads / SciPy) and hang or take minutes, so they were intentionally
  skipped. The lightweight unit-test subset
  (`test_cli`, `test_check_environment`, `test_install_requirements`,
  `test_flat_budget`) was selected to run but the terminal was interrupted
  before the final result came back — the flat-budget file itself is confirmed
  green.
- I did NOT modify the CLI / simple GUI to fill the *entire* quality/budget flow
  beyond what the engine now exposes. `himawari_cli.py` / `himawari_tui.py` /
  `himawari_lowram_simple.py` were already wired to the new engine API
  (they call `processor.OUTPUT_QUALITY_LEVELS`, `flat_map_pixel_budget`, etc.);
  those calls now resolve because the engine implements them.
- Docs (`README.md`, `Details.md`) still describe the flat-map quality feature
  from the earlier session; they are consistent with the now-implemented API
  but were not re-audited this session.
- The simple GUI (`himawari_lowram_simple.py`) still references
  `h.output_quality_resolution_deg` etc. via the imported engine module; since
  those now exist, simple-gui should work. It compiles.

---

## 4. Commands / how to verify

```bash
# compile every entry point (fast sanity check)
python -m py_compile himawari_lowram_processor.py himawari_lowram_simple.py himawari_cli.py himawari_tui.py

# the new flat-map tests (confirmed green)
python -m pytest tests/test_flat_budget.py -q

# lightweight unit subset (fast, pure-logic; safe to run)
python -m pytest tests/test_cli.py tests/test_check_environment.py tests/test_install_requirements.py tests/test_flat_budget.py -q

# heavy / may be slow (use only with patience):
python -m pytest tests/test_processor.py tests/test_true_color_quality.py test_new_features.py -q
```

---

## 5. Recommended next steps (for the next person)

1. Run the lightweight subset above to completion and confirm the count, then
   decide whether the heavy `test_processor` / `test_true_color_quality` are
   worth a slow full run on this machine (they may mainly verify pre-existing
   behaviour that is unrelated to this feature set).
2. Optionally re-audit `README.md` / `Details.md` against the now-real engine
   API and correct anything that assumed a different preset set.
3. TUI polish is done; a quick manual eyeball via `python himawari_tui.py`
   (interactive) is worthwhile to confirm the new header rule / selection-fill /
   review grouping look good on a real terminal.
4. Commit the changes (git is on branch `test-4`, head `52046f1`); nothing has
   been committed this session.

---

## 6. Project context (unchanged)

- Engine: `himawari_lowram_processor.py` (single-file engine + full Tk GUI).
- Simple GUI: `himawari_lowram_simple.py`; CLI: `himawari_cli.py`;
  TUI: `himawari_tui.py`.
- Tests in `tests/` plus a root-level `test_new_features.py`.
- Repo: `https://github.com/ifung-0/Himawari-9-HSD-to-PNG-converter.git`.
