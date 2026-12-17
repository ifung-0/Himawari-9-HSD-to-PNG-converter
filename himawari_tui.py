#!/usr/bin/env python3
"""Himawari-8/9 Low-RAM Processor - Text User Interface (TUI).

A modern, keyboard-driven terminal studio for the same low-RAM processing
engine used by the GUI (``himawari_lowram_processor.py``) and the command-line
interface (``himawari_cli.py``). Built purely with Python's standard ``curses``
library so it works over SSH, minimal Linux servers, and Windows terminals
(with ``windows-curses``) without extra dependencies.

Highlights:
  * Two-column live dashboard showing current scan, product, projection,
    active overlays, RAM budget, and readiness status alongside navigation.
  * Framed settings tables with inline boolean pills, choice chevrons,
    scrollbar indicators, and a live Field Inspector card.
  * Instant keyboard shortcuts: arrows or j/k to move, Left/Right to toggle or
    cycle, Enter/Space to edit, '/' to filter long choice lists, 's' to save,
    'r' to render, '?' for help, q or Esc to go back.
  * Shares ``himawari_gui_settings.json`` with the Full GUI.

Launch:
    python himawari_tui.py

If curses is unavailable or stdout is not an interactive terminal, the TUI
gracefully falls back to the interactive menu in ``himawari_cli.py``.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Locate the processor engine (deferred until launch so --help and pure-logic
# unit tests stay fast and import-light).
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_PROCESSOR_IMPORT_NAME = "himawari_lowram_processor"
_PROCESSOR_FILENAMES = (
    "himawari_lowram_processor.py",
    "himawari_lowram_processor_claude.py",
)

MAIN_MENU_ITEMS: tuple[str, ...] = (
    "Source & Output settings",
    "Map & Overlay settings",
    "Processing & Performance settings",
    "\u2500" * 40,
    "Output & temp folders",
    "Review all settings",
    "Save settings",
    "\u2500" * 40,
    "Check environment",
    "Run render",
    "Render 3 true color styles",
    "Update program (GitHub)",
    "\u2500" * 40,
    "Quit",
)

# Visual metadata paired with MAIN_MENU_ITEMS indices for the framed dashboard.
# Every icon is chosen from single-column Unicode geometric/symbol blocks (no
# double-width emoji) so alignment stays exact across Windows Terminal & SSH.
_MENU_DECORATIONS: dict[int, tuple[str, str]] = {
    0: ("\u25c7", "1"),   # Source & Output
    1: ("\u25a3", "2"),   # Map & Overlays
    2: ("\u2756", "3"),   # Processing & Performance
    4: ("\u25a4", "4"),   # Folders
    5: ("\u2630", "5"),   # Review all settings
    6: ("\u25c8", "s"),   # Save settings
    8: ("\u2713", "6"),   # Check environment
    9: ("\u25b6", "r"),   # Run render
    10: ("\u2726", "7"),  # Render 3 true color styles
    11: ("\u2193", "8"),  # Update program
    13: ("\u00d7", "q"),  # Quit
}

_MENU_SECTION_HEADERS: dict[int, str] = {
    3: "Workspace",
    7: "Actions",
    12: "",
}


def _candidate_dirs() -> list[Path]:
    home = Path.home()
    return [
        _HERE,
        _HERE.parent,
        Path.cwd(),
        home / "Downloads",
        home / "Desktop",
        home / "OneDrive" / "Desktop",
        home / "OneDrive" / "Desktop" / "coding projects",
        home / "Desktop" / "coding projects",
    ]


def _find_processor_path() -> Path | None:
    for directory in _candidate_dirs():
        for filename in _PROCESSOR_FILENAMES:
            candidate = directory / filename
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


def load_processor() -> Any:
    """Import and return the processor engine module."""
    if _PROCESSOR_IMPORT_NAME in sys.modules:
        return sys.modules[_PROCESSOR_IMPORT_NAME]

    path = _find_processor_path()
    if path is None:
        searched = "\n".join(f"  - {d}" for d in _candidate_dirs())
        raise SystemExit(
            "ERROR: could not find the processor engine "
            f"('{_PROCESSOR_FILENAMES[0]}' or '{_PROCESSOR_FILENAMES[1]}').\n"
            "The text interface needs the main processor file next to it. Looked in:\n"
            f"{searched}"
        )

    processor_dir = str(path.parent)
    if processor_dir not in sys.path:
        sys.path.insert(0, processor_dir)

    try:
        spec = importlib.util.spec_from_file_location(_PROCESSOR_IMPORT_NAME, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"could not create an import spec for {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[_PROCESSOR_IMPORT_NAME] = module
        spec.loader.exec_module(module)
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(
            f"ERROR: could not load the processing engine: {exc}\n"
            "Make sure the required packages are installed:\n"
            "    python -m pip install -r requirements.txt\n"
            "or run the environment check:\n"
            "    python check_environment.py"
        ) from exc
    return module


# ---------------------------------------------------------------------------
# Pure-logic field, formatting, and dashboard model (unit-testable without curses).
# ---------------------------------------------------------------------------
class Field:
    """One editable setting in a screen."""

    __slots__ = ("attr", "label", "kind", "choices", "help")

    def __init__(
        self,
        attr: str,
        label: str,
        kind: str,
        choices: list[str] | None = None,
        help: str = "",
    ) -> None:
        self.attr = attr
        self.label = label
        self.kind = kind
        self.choices = choices or []
        self.help = help


def is_menu_separator(item: str) -> bool:
    """Return True when ``item`` is a visual horizontal rule rather than a command."""
    return bool(item) and (item == "-" * len(item) or item == "\u2500" * len(item))


def step_menu_index(items: list[str], pos: int, direction: int) -> int:
    """Move ``pos`` by ``direction`` (+1 / -1), wrapping and skipping separator rows."""
    if not items:
        return 0
    selectable = [idx for idx, item in enumerate(items) if not is_menu_separator(item)]
    if not selectable:
        return 0
    total = len(items)
    candidate = pos
    for _ in range(total):
        candidate = (candidate + direction) % total
        if not is_menu_separator(items[candidate]):
            return candidate
    return selectable[0]


def clamp_menu_index(items: list[str], start: int) -> int:
    """Clamp ``start`` to a valid non-separator row index."""
    if not items:
        return 0
    pos = max(0, min(start, len(items) - 1))
    if not is_menu_separator(items[pos]):
        return pos
    return step_menu_index(items, pos, 1)


def truncate_middle(text: str, max_len: int) -> str:
    """Shorten a long path or URL from the middle so start & end stay visible."""
    if max_len <= 0:
        return ""
    if len(text) <= max_len:
        return text
    if max_len <= 3:
        return text[:max_len]
    left = (max_len - 1) // 2
    right = max_len - 1 - left
    return text[:left] + "\u2026" + text[-right:]


def terminal_columns(min_w: int = 44, max_w: int = 110) -> int:
    """Return live terminal width clamped to a clean readable range."""
    try:
        cols = int(shutil.get_terminal_size((80, 24)).columns)
    except Exception:  # noqa: BLE001
        cols = 80
    return max(min_w, min(max_w, max(20, cols - 2)))


def compute_dashboard_layout(max_y: int, max_x: int, top: int = 2) -> dict[str, Any]:
    """Compute proportional dashboard geometry for any terminal width/height.

    * Wide terminals (>= 84 cols): side-by-side Navigation (40%) + Active Config (60%).
    * Narrow terminals (< 84 cols, >= 19 rows): compact live Summary bar on top + Navigation below.
    * Compact terminals (< 19 rows): full-width Navigation only to maximize rows.
    """
    avail_h = max(5, max_y - top - 2)
    full_w = max(10, max_x - 2)
    if max_x >= 84 and avail_h >= 8:
        left_w = max(36, min(58, int(round(max_x * 0.40))))
        right_x = 1 + left_w + 1
        right_w = max(24, max_x - right_x - 1)
        return {
            "mode": "split",
            "nav_y": top,
            "nav_x": 1,
            "nav_w": left_w,
            "nav_h": avail_h,
            "right_y": top,
            "right_x": right_x,
            "right_w": right_w,
            "right_h": avail_h,
        }
    if avail_h >= 12:
        summary_h = 5
        return {
            "mode": "stacked",
            "summary_y": top,
            "summary_x": 1,
            "summary_w": full_w,
            "summary_h": summary_h,
            "nav_y": top + summary_h,
            "nav_x": 1,
            "nav_w": full_w,
            "nav_h": max(5, avail_h - summary_h),
        }
    return {
        "mode": "compact",
        "nav_y": top,
        "nav_x": 1,
        "nav_w": full_w,
        "nav_h": avail_h,
    }


def format_progress_bar(current: int | None, total: int | None, width: int | None = None) -> str:
    """Render a crisp Unicode block progress bar scaled to live terminal width."""
    if current is None or total is None or total <= 0:
        return ""
    if width is None:
        cols = terminal_columns(min_w=40, max_w=120)
        width = max(10, min(30, cols // 4))
    ratio = max(0.0, min(1.0, float(current) / float(total)))
    filled = int(round(ratio * width))
    bar = "\u2588" * filled + "\u2591" * max(0, width - filled)
    return f"[{bar}] {int(round(ratio * 100)):3d}%"


def format_value(kind: str, value: Any) -> str:
    """Render a setting value for display."""
    if kind == "bool":
        return "\u25cf ON " if bool(value) else "\u25cb off"
    if value is None:
        return ""
    text = str(value)
    if not text:
        return "(empty)"
    return text


def format_field_display(field: Field, value: Any) -> str:
    """Format a value with subtle UI affordances (choice chevrons / color glyph)."""
    base = format_value(field.kind, value)
    if field.kind == "choice":
        return f"\u25c2 {base} \u25b8"
    if field.kind == "text" and field.attr.endswith("_color") and base != "(empty)":
        return f"\u25a0 {base}"
    return base


def format_field_hint(field: Field) -> str:
    """Return a clear inspector description for a setting field."""
    if field.help:
        return field.help
    if field.kind == "bool":
        return "Toggle ON / off with Enter, Space, or Left/Right arrow keys."
    if field.kind == "choice":
        preview = ", ".join(field.choices[:5])
        suffix = f", ... ({len(field.choices)} options)" if len(field.choices) > 5 else ""
        return f"Cycle with Left/Right or press Enter for a searchable list: {preview}{suffix}."
    if field.kind == "int":
        return "Whole number setting. Press Enter to edit at the bottom prompt."
    if field.kind == "float":
        return "Decimal numeric setting. Press Enter to edit at the bottom prompt."
    return "Text setting. Press Enter to edit (Ctrl+U clears, Esc cancels)."


def coerce_value(kind: str, raw: str, current: Any) -> tuple[bool, Any, str]:
    """Convert text typed by the user into the proper type."""
    raw = raw.strip()
    if kind == "text":
        return True, raw, ""
    if kind == "int":
        try:
            return True, int(raw), ""
        except ValueError:
            return False, current, f"'{raw}' is not a whole number."
    if kind == "float":
        try:
            return True, float(raw), ""
        except ValueError:
            return False, current, f"'{raw}' is not a number."
    return False, current, f"Cannot edit a {kind} field by typing."


def cycle_choice(choices: list[str], current: Any, direction: int) -> Any:
    """Return the next/previous value in ``choices`` (wrapping)."""
    if not choices:
        return current
    try:
        index = choices.index(current)
    except ValueError:
        return choices[0]
    return choices[(index + direction) % len(choices)]


def build_screens(processor: Any) -> list[tuple[str, list[Field]]]:
    """Build the grouped settings screens using the engine's live choice lists."""
    composites = sorted(processor.COMPOSITE_BANDS.keys())
    quality_levels = [
        processor.CUSTOM_QUALITY_LABEL,
        *[n for n in processor.output_quality_names() if n != processor.CUSTOM_QUALITY_LABEL],
    ]
    chunk_choices = list(processor.DASK_CHUNK_CHOICES)
    crosshair_types = list(processor.CROSSHAIR_TYPES)
    image_formats = list(getattr(processor, "SUPPORTED_RASTER_FORMATS", ("png", "tif", "jpg", "webp")))
    export_aspects = list(getattr(processor, "EXPORT_ASPECT_ORDER", ("None (map bounds)",)))
    ir_colormaps = list(getattr(processor, "IR_COLORMAPS", ("none", "dvorak_bd", "rainbow_ir", "water_vapor", "inferno")))
    hud_positions = list(getattr(processor, "HUD_POSITIONS", ("bottom-left", "bottom-right", "top-left", "top-right")))
    overlay_themes = list(getattr(processor, "OVERLAY_THEME_ORDER", ())) or list(processor.OVERLAY_THEMES.keys())
    custom_theme = getattr(processor, "OVERLAY_THEME_CUSTOM", "Custom (keep my colors)")
    if custom_theme not in overlay_themes:
        overlay_themes = [custom_theme, *overlay_themes]

    source_output = (
        "Source & Output",
        [
            Field("user_url", "Source URL", "text", help="NOAA AWS Himawari AHI folder/segment URL (or press 'b' on dashboard to browse scans)."),
            Field("mode", "Mode", "choice", ["Single Image", "Timelapse"], help="Single frame or multi-frame GIF/MP4 timelapse."),
            Field("composite_choice", "Product / band", "choice", composites, help="Satellite composite or single AHI band (press Enter & '/' to search)."),
            Field("hours_back", "Timelapse hours back", "int", help="Lookback window (1-240 hours) for Timelapse mode."),
            Field("interval_minutes", "Timelapse interval (min)", "int", help="Minutes between frames (Himawari scans every 10 min)."),
            Field("fps", "Timelapse fps", "int", help="Playback frames per second for GIF / MP4 animations."),
            Field("timelapse_format", "Timelapse format", "choice", ["gif", "mp4"], help="Animation container (mp4 requires imageio-ffmpeg)."),
            Field("image_format", "Image format", "choice", image_formats, help="Output raster format: png, jpg, webp, or tif (GeoTIFF)."),
            Field("image_quality", "JPG / WebP quality (50-100)", "int", help="Compression quality for JPEG and WebP exports."),
            Field("export_aspect_preset", "Export aspect / size preset", "choice", export_aspects, help="Optional center-crop & resize (e.g. 16:9 4K wallpaper, 1:1, 9:16)."),
            Field("output_template", "Output filename template", "text", help="Tokens: {area}, {scan_time}, {product}, {mode}, {band}, {format}."),
        ],
    )

    map_overlays = (
        "Map & Overlays",
        [
            Field("map_view", "Map view", "choice", ["native", "flat"], help="native = full round geostationary disk; flat = Web Mercator crop."),
            Field("zoom_earth_style", "Zoom Earth style flat map", "bool", help="Blend Blue Marble basemap under clouds (auto-switches to flat view)."),
            Field("flat_min_lat", "Flat map min latitude", "float", help="Southern bound (-85 to 85 deg) for flat-map output."),
            Field("flat_max_lat", "Flat map max latitude", "float", help="Northern bound (-85 to 85 deg) for flat-map output."),
            Field("flat_min_lon", "Flat map min longitude", "float", help="Western bound (-360 to 360 deg; Himawari disk ~80E..200E)."),
            Field("flat_max_lon", "Flat map max longitude", "float", help="Eastern bound (-360 to 360 deg; Himawari disk ~80E..200E)."),
            Field(
                "output_quality",
                "Output quality",
                "choice",
                quality_levels,
                help="Higher = sharper flat maps (auto-fits RAM pixel budget). Native is always full res.",
            ),
            Field(
                "flat_resolution_deg",
                "Flat map resolution (deg/px)",
                "float",
                help="Direct resolution override. Editing updates Output quality to match or Custom.",
            ),
            Field("overlay_theme", "Overlay theme", "choice", overlay_themes, help="Applies coordinated overlay colours, or Custom to keep yours."),
            Field("add_border_lines", "Coastlines & borders", "bool", help="Draw GSHHS/WDBII coastlines and country borders."),
            Field("border_line_color", "Border colour", "text", help="CSS colour name, #RRGGBB, or R,G,B (e.g. #d8dee8)."),
            Field("border_line_width", "Border width", "float", help="Stroke width in base pixels (scales with output resolution)."),
            Field("add_map_labels", "Map labels", "bool", help="Draw curated country/city labels on the map."),
            Field("map_label_size", "Label size", "int", help="Base font size for place labels (6-96)."),
            Field("map_label_color", "Label colour", "text", help="Hex colour such as #ebeef2."),
            Field("add_night_boundary", "Night boundary line", "bool", help="Draw solar day/night terminator curve."),
            Field("night_boundary_color", "Night boundary colour", "text", help="Hex colour such as #91b4d7."),
            Field("add_crosshair", "Crosshair", "bool", help="Draw a center alignment marker on the output."),
            Field("crosshair_type", "Crosshair type", "choice", crosshair_types),
            Field("crosshair_color", "Crosshair colour", "text", help="Hex colour such as #7c3cff."),
            Field("add_typhoon_tracks", "Typhoon tracks (when data available)", "bool", help="Overlay active/historical tropical cyclone tracks."),
            Field("typhoon_track_color", "Typhoon track colour", "text", help="Hex colour such as #ff3b3b."),
            Field("typhoon_data_source", "Typhoon data (auto/file/URL)", "text", help="'auto' fetches ATCF/IBTrACS, or supply a local JSON/GeoJSON path/URL."),
            Field("follow_typhoon", "Follow active typhoon (timelapse)", "bool", help="Pan flat-map crop frame-by-frame to keep the active storm eye centered."),
            Field("follow_typhoon_span_deg", "Storm follow half-span (deg)", "float", help="Half-width in degrees around the storm eye (2-55 deg)."),
            Field("ir_colormap", "IR thermal colormap", "choice", ir_colormaps, help="Apply Dvorak BD, Rainbow IR, Water Vapor, or Inferno LUT to IR bands."),
            Field("add_ir_colorbar", "IR temperature colorbar", "bool", help="Draw a -90C..+30C temperature legend when an IR colormap is active."),
            Field("add_timestamp_hud", "Timestamp & satellite HUD", "bool", help="Burn scan UTC/local clock + satellite + product badge into a corner."),
            Field("hud_tz_offset_hours", "HUD local UTC offset (hours)", "float", help="Optional local clock offset beside UTC (-14 to +14, e.g. +8 or +9)."),
            Field("hud_position", "HUD badge corner", "choice", hud_positions, help="Corner where the translucent timestamp HUD badge is drawn."),
        ],
    )

    processing = (
        "Processing & Performance",
        [
            Field("auto_download", "Auto-download missing files", "bool", help="Download missing HSD segments from NOAA AWS automatically."),
            Field("gpu_acceleration", "GPU acceleration", "bool", help="Experimental CuPy true-color math (requires NVIDIA CUDA + CuPy)."),
            Field("use_night_fallback", "Night fallback", "bool", help="Blend infrared B13 in nighttime pixels for visible/true-color products."),
            Field("night_fallback_mode", "Night fallback mode", "choice", ["hybrid", "whole_frame_ir"]),
            Field("download_workers", "Download workers", "int", help="Concurrent segment downloads (1-4; higher uses more bandwidth)."),
            Field("dask_num_workers", "Dask workers", "int", help="Dask thread workers (1 = lowest RAM, 2 = faster on >=8 GiB)."),
            Field("dask_chunk_size", "Dask chunk size", "choice", chunk_choices, help="Smaller chunks reduce peak RAM usage."),
            Field("ram_limit_gb", "RAM limit (GiB)", "float", help="Soft RAM target (also determines auto flat-map pixel tier)."),
            Field("max_safe_png_pixels", "Max safe PNG pixels", "int", help="Above this pixel count, outputs auto-switch from PNG to GeoTIFF."),
            Field("max_flat_map_pixels", "Max flat-map pixels (0 = auto)", "int", help="Explicit flat-map pixel cap; 0 uses RAM-tiered budget."),
            Field("flat_map_interpolation", "Flat-map interpolation", "choice", ["bilinear", "nearest"], help="bilinear = smoother clouds; nearest = sharper/faster."),
            Field("resampler", "Resampler", "choice", ["native", "nearest"]),
            Field("delete_timelapse_frames", "Delete timelapse frames", "bool", help="Remove individual PNG frames after assembling GIF/MP4."),
            Field("allow_quality_fallback", "Allow quality fallback", "bool", help="Allow lower-quality composite fallbacks when optional libs are missing."),
            Field("segment_aware_downloads", "Segment-aware downloads", "bool", help="Skip off-region FLDK segments on regional flat-map crops."),
            Field("write_metadata_sidecar", "Write metadata sidecar", "bool", help="Write .json metadata + GIS world (.pgw/.prj) files beside outputs."),
            Field("max_temp_cache_gb", "Max temp cache GiB (0=off)", "float", help="Auto-prune oldest cached segment files after runs when cache exceeds this size."),
        ],
    )

    return [source_output, map_overlays, processing]


# ---------------------------------------------------------------------------
# Application state & pure dashboard summary (independent of curses).
# ---------------------------------------------------------------------------
class TuiState:
    def __init__(self, processor: Any) -> None:
        self.processor = processor
        loaded = processor.load_gui_settings()
        if loaded:
            config, output_dir, temp_dir = loaded
        else:
            config = processor.default_config()
            output_dir = processor.OUTPUT_DIR
            temp_dir = processor.TEMP_DIR
        self.values: dict[str, Any] = dict(config.__dict__)
        self.values["satellite_layer_mode"] = "standard"
        self.output_dir = Path(output_dir)
        self.temp_dir = Path(temp_dir)
        self.screens = build_screens(processor)
        self.dirty = False

    def build_config(self) -> Any:
        return self.processor.ProcessorConfig(**self.values)

    def save(self) -> str:
        try:
            self.processor.save_gui_settings(self.build_config(), self.output_dir, self.temp_dir)
            self.dirty = False
            return f"Saved settings to {self.processor.GUI_SETTINGS_FILE}"
        except Exception as exc:  # noqa: BLE001
            return f"Could not save settings: {exc}"

    def apply_output_temp(self) -> None:
        """Point the engine at the chosen output/temp folders for this run."""
        self.processor.OUTPUT_DIR = self.output_dir
        self.processor.TEMP_DIR = self.temp_dir


def build_dashboard_summary(state: TuiState) -> dict[str, Any]:
    """Compute a structured live summary for the TUI right-hand dashboard pane."""
    proc = state.processor
    v = state.values
    status_kind = "ok"
    status_label = "READY"
    status_detail = "Configuration validated and ready to render."
    try:
        cfg = state.build_config()
        setup = proc.build_setup_status(cfg, state.output_dir, state.temp_dir)
        if not setup.ok:
            status_kind = "err"
            status_label = f"{len(setup.errors)} ISSUE(S)"
            status_detail = setup.errors[0] if setup.errors else "Fix configuration before running."
        elif setup.warnings:
            status_kind = "warn"
            status_label = f"READY ({len(setup.warnings)} WARN)"
            status_detail = setup.warnings[0]
    except Exception as exc:  # noqa: BLE001
        status_kind = "err"
        status_label = "INVALID"
        status_detail = str(exc)

    url = str(v.get("user_url") or "").strip()
    if url:
        try:
            info = proc.parse_url(url)
            scan_summary = f"{info.sat_id} {info.area} {info.timestamp}"
        except Exception:
            scan_summary = url
    else:
        scan_summary = "(not set)"

    mode = str(v.get("mode", "Single Image"))
    if mode == "Timelapse":
        mode_summary = (
            f"Timelapse  {v.get('hours_back')}h / {v.get('interval_minutes')}m / "
            f"{v.get('fps')} fps ({v.get('timelapse_format', 'gif')})"
        )
    else:
        mode_summary = f"Single Image ({v.get('image_format', 'png')})"

    is_flat = proc.normalized_map_view(str(v.get("map_view", "native"))) == "flat"
    if is_flat:
        quality = proc.output_quality_for_resolution(v.get("flat_resolution_deg"))
        zoom_tag = " + Zoom Earth" if v.get("zoom_earth_style") else ""
        view_summary = f"Flat Web Mercator{zoom_tag} ({quality})"
        bounds_summary = (
            f"lat {v.get('flat_min_lat'):g}..{v.get('flat_max_lat'):g}  "
            f"lon {v.get('flat_min_lon'):g}..{v.get('flat_max_lon'):g}  "
            f"({v.get('flat_resolution_deg'):g} deg/px)"
        )
    else:
        view_summary = "Native full-disk (geostationary)"
        bounds_summary = "Full sensor disk resolution"

    overlays = [
        ("Borders", bool(v.get("add_border_lines"))),
        ("Labels", bool(v.get("add_map_labels"))),
        ("Night", bool(v.get("add_night_boundary"))),
        ("Crosshair", bool(v.get("add_crosshair"))),
        ("Typhoons", bool(v.get("add_typhoon_tracks"))),
        ("HUD", bool(v.get("add_timestamp_hud"))),
    ]

    gpu_text = "ON" if v.get("gpu_acceleration") else "off"
    perf_summary = (
        f"RAM {v.get('ram_limit_gb'):g} GiB \u2022 DL {v.get('download_workers')} "
        f"\u2022 Dask {v.get('dask_num_workers')} ({v.get('dask_chunk_size')}) \u2022 GPU {gpu_text}"
    )

    est_time = "—"
    est_detail = "Set a valid scan URL to estimate duration."
    try:
        cfg_for_est = state.build_config()
        est = proc.estimate_run_time(cfg_for_est, temp_dir=state.temp_dir)
        est_time = est.format_short()
        est_detail = est.format_breakdown()
    except Exception:
        pass

    return {
        "status_kind": status_kind,
        "status_label": status_label,
        "status_detail": status_detail,
        "scan": scan_summary,
        "product": str(v.get("composite_choice", "")),
        "mode": mode_summary,
        "view": view_summary,
        "bounds": bounds_summary,
        "overlays": overlays,
        "perf": perf_summary,
        "est_time": est_time,
        "est_detail": est_detail,
        "output_dir": str(state.output_dir),
        "temp_dir": str(state.temp_dir),
    }


# ---------------------------------------------------------------------------
# Shared "leave curses, run with normal stdout" helpers.
# ---------------------------------------------------------------------------
def run_processing(state: TuiState) -> None:
    processor = state.processor
    state.apply_output_temp()
    try:
        config = state.build_config()
        processor.validate_configuration(config)
    except Exception as exc:  # noqa: BLE001
        print(f"Cannot start: {exc}")
        return
    est_sec: float | None = None
    try:
        est = processor.estimate_run_time(config, temp_dir=state.temp_dir)
        est_sec = est.total_seconds
        print(f"Estimated time: {est.format_breakdown()}")
    except Exception:
        pass
    eta = processor.ProgressEtaEstimator()
    eta.start_run(estimated_total_seconds=est_sec)

    def progress(message: str, current: int | None, total: int | None) -> None:
        text = eta.format_live_eta(message, current, total)
        if current is not None and total:
            bar = format_progress_bar(current, total)
            suffix = f" ({text})" if text else ""
            print(f"{bar} [{current}/{total}] {message}{suffix}")
        else:
            suffix = f" ({text})" if text else ""
            print(f"  \u2022 {message}{suffix}")

    print("Starting render. Press Ctrl+C to cancel.\n")
    try:
        outputs = processor.run(config, progress=progress)
    except KeyboardInterrupt:
        print("\nCancelled.")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"\nRender failed: {exc}")
        return
    print("\nFinished. Outputs:")
    for output in outputs:
        print(f"  \u2714 {output}")


def run_true_color_styles(state: TuiState) -> None:
    """Render True Color Reproduction across all three map-style cells."""
    processor = state.processor
    state.apply_output_temp()
    try:
        config = state.build_config()
        base = processor.true_color_style_base_config(config)
        processor.validate_configuration(base)
    except Exception as exc:  # noqa: BLE001
        print(f"Cannot start: {exc}")
        return
    est_sec: float | None = None
    try:
        est = processor.estimate_true_color_set_time(base, temp_dir=state.temp_dir)
        est_sec = est.total_seconds
        print(f"Estimated total time: {est.format_breakdown()}")
    except Exception:
        pass
    eta = processor.ProgressEtaEstimator()
    eta.start_run(estimated_total_seconds=est_sec)

    def progress(message: str, current: int | None, total: int | None) -> None:
        text = eta.format_live_eta(message, current, total)
        if current is not None and total:
            bar = format_progress_bar(current, total)
            suffix = f" ({text})" if text else ""
            print(f"{bar} [{current}/{total}] {message}{suffix}")
        else:
            suffix = f" ({text})" if text else ""
            print(f"  \u2022 {message}{suffix}")

    print(
        f"Rendering True Color Reproduction in {len(processor.TRUE_COLOR_STYLE_SET)} "
        "cells: native round disk, standard flat map, and Zoom Earth-style flat "
        "map.\nPress Ctrl+C to cancel.\n"
    )
    try:
        outputs = processor.run_true_color_style_set(config, progress=progress)
    except KeyboardInterrupt:
        print("\nCancelled.")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"\nFailed: {exc}")
        return
    print("\nFinished. Outputs:")
    for output in outputs:
        print(f"  \u2714 {output}")


def run_environment_check(state: TuiState) -> None:
    script = _HERE / "check_environment.py"
    if not script.is_file():
        script = Path(state.processor.PROJECT_DIR) / "check_environment.py"
    print("Running environment check...\n")
    try:
        subprocess.call([sys.executable, str(script)], cwd=str(script.parent))
    except Exception as exc:  # noqa: BLE001
        print(f"Could not run the environment check: {exc}")


def run_self_update(state: TuiState) -> None:
    processor = state.processor
    branch = getattr(processor, "GITHUB_QUICK_FIX_BRANCH", "main")
    print(f"Updating from the '{branch}' branch of github.com/{processor.GITHUB_REPO} ...\n")
    try:
        summary = processor.perform_self_update(
            Path(processor.PROJECT_DIR), log=print, branch=branch
        )
    except Exception as exc:  # noqa: BLE001
        print(f"Update failed: {exc}")
        return
    info = summary if isinstance(summary, dict) else {}
    updated = ", ".join(info.get("updated", []) or []) or "(none)"
    backup_dir = info.get("backup_dir", "")
    print("\nUpdate complete.")
    print(f"  Updated files: {updated}")
    if backup_dir:
        print(f"  Backup saved to: {backup_dir}")
    print("  Please restart the text interface to use the new version.")


# ---------------------------------------------------------------------------
# Field cross-reconciliation (pure logic; testable without curses).
# ---------------------------------------------------------------------------
def _reconcile_output_quality(state: TuiState, attr: str) -> str:
    """Keep dependent fields (quality/resolution, map_view/zoom, theme, GPU) consistent."""
    proc = state.processor
    notice = ""

    if attr == "zoom_earth_style" and bool(state.values.get("zoom_earth_style")):
        if proc.normalized_map_view(state.values.get("map_view", proc.MAP_VIEW)) != "flat":
            state.values["map_view"] = "flat"
            notice = " (switched Map view to flat)"

    elif attr == "map_view":
        if proc.normalized_map_view(state.values.get("map_view", proc.MAP_VIEW)) == "native":
            if bool(state.values.get("zoom_earth_style")):
                state.values["zoom_earth_style"] = False
                notice = " (cleared Zoom Earth style for native view)"

    elif attr == "overlay_theme":
        try:
            themed = proc.apply_overlay_theme(state.build_config())
            for color_key in (
                "border_line_color",
                "map_label_color",
                "night_boundary_color",
                "crosshair_color",
                "overlay_theme",
            ):
                state.values[color_key] = getattr(themed, color_key)
        except Exception:
            pass

    elif attr in ("border_line_color", "map_label_color", "night_boundary_color", "crosshair_color"):
        custom_theme = getattr(proc, "OVERLAY_THEME_CUSTOM", "Custom (keep my colors)")
        state.values["overlay_theme"] = custom_theme

    elif attr == "gpu_acceleration" and bool(state.values.get("gpu_acceleration")):
        try:
            gpu_status = proc.gpu_support_status()
            if not gpu_status.ok:
                state.values["gpu_acceleration"] = False
                return f"GPU unavailable ({gpu_status.detail})"
        except Exception:
            pass

    if attr == "output_quality":
        deg = proc.output_quality_resolution_deg(state.values.get("output_quality"))
        if deg is not None:
            if proc.normalized_map_view(state.values.get("map_view", proc.MAP_VIEW)) == "flat":
                try:
                    provisional = proc.ProcessorConfig(**state.values)
                    budget = proc.flat_map_pixel_budget(provisional)
                    deg, adjusted = proc.flat_resolution_for_budget(
                        float(state.values.get("flat_min_lat", proc.FLAT_MIN_LAT)),
                        float(state.values.get("flat_max_lat", proc.FLAT_MAX_LAT)),
                        float(state.values.get("flat_min_lon", proc.FLAT_MIN_LON)),
                        float(state.values.get("flat_max_lon", proc.FLAT_MAX_LON)),
                        deg,
                        max_pixels=budget,
                    )
                    if adjusted:
                        notice = f" (budget-fitted to {deg:g} deg/px)"
                except Exception:
                    pass
            state.values["flat_resolution_deg"] = deg
            state.values["output_quality"] = proc.output_quality_for_resolution(deg)

    elif attr == "flat_resolution_deg":
        state.values["output_quality"] = proc.output_quality_for_resolution(
            state.values.get("flat_resolution_deg")
        )

    return notice


# ---------------------------------------------------------------------------
# curses front-end. All curses calls live below this line so the pure-logic
# layer above stays importable and unit-testable without a terminal.
# ---------------------------------------------------------------------------

# Color pair IDs (initialized in _init_colors)
_CP_TITLE = 1
_CP_HEADER = 2
_CP_HIGHLIGHT = 3
_CP_STATUS = 4
_CP_DIM = 5
_CP_ON = 6
_CP_OFF = 7
_CP_BORDER = 8
_CP_SECTION = 9
_CP_SELECTED = 10
_CP_VALUE = 11
_CP_ERROR = 12
_CP_WARN = 13
_CP_BADGE_OK = 14
_CP_BADGE_WARN = 15
_CP_BADGE_ERR = 16
_CP_KEY = 17


def _init_colors() -> None:
    """Initialize the color palette. Degrades gracefully on monochrome terminals."""
    import curses

    if not curses.has_colors():
        return
    curses.start_color()
    try:
        curses.use_default_colors()
        bg = -1
    except curses.error:
        bg = curses.COLOR_BLACK
    curses.init_pair(_CP_TITLE,      curses.COLOR_CYAN,    bg)
    curses.init_pair(_CP_HEADER,     curses.COLOR_WHITE,   curses.COLOR_BLUE)
    curses.init_pair(_CP_HIGHLIGHT,  curses.COLOR_YELLOW,  bg)
    curses.init_pair(_CP_STATUS,     curses.COLOR_GREEN,   bg)
    curses.init_pair(_CP_DIM,        curses.COLOR_WHITE,   bg)
    curses.init_pair(_CP_ON,         curses.COLOR_GREEN,   bg)
    curses.init_pair(_CP_OFF,        curses.COLOR_WHITE,   bg)
    curses.init_pair(_CP_BORDER,     curses.COLOR_CYAN,    bg)
    curses.init_pair(_CP_SECTION,    curses.COLOR_MAGENTA, bg)
    curses.init_pair(_CP_SELECTED,   curses.COLOR_BLACK,   curses.COLOR_CYAN)
    curses.init_pair(_CP_VALUE,      curses.COLOR_CYAN,    bg)
    curses.init_pair(_CP_ERROR,      curses.COLOR_RED,     bg)
    curses.init_pair(_CP_WARN,       curses.COLOR_YELLOW,  bg)
    curses.init_pair(_CP_BADGE_OK,   curses.COLOR_BLACK,   curses.COLOR_GREEN)
    curses.init_pair(_CP_BADGE_WARN, curses.COLOR_BLACK,   curses.COLOR_YELLOW)
    curses.init_pair(_CP_BADGE_ERR,  curses.COLOR_WHITE,   curses.COLOR_RED)
    curses.init_pair(_CP_KEY,        curses.COLOR_CYAN,    bg)


def _handle_terminal_resize(stdscr: Any) -> None:
    """Sync curses internal screen buffers after a terminal window resize."""
    import curses

    try:
        if hasattr(curses, "resize_term"):
            curses.resize_term(0, 0)
    except curses.error:
        pass
    try:
        stdscr.clear()
    except curses.error:
        pass


def _safe_addstr(win: Any, y: int, x: int, text: str, attr: int = 0) -> None:
    """addstr that never raises if text would run past the window edge."""
    import curses

    try:
        max_y, max_x = win.getmaxyx()
        if y < 0 or y >= max_y or x < 0 or x >= max_x - 1:
            return
        avail = max(0, max_x - x - 1)
        if avail <= 0:
            return
        win.addstr(y, x, text[:avail], attr)
    except curses.error:
        pass


def _panel(
    stdscr: Any,
    y: int,
    x: int,
    w: int,
    h: int,
    title: str = "",
    right_title: str = "",
    border_pair: int = _CP_BORDER,
) -> None:
    """Draw a sleek rounded Unicode card frame (╭─ Title ───╮)."""
    import curses

    if w < 4 or h < 3:
        return
    max_y, max_x = stdscr.getmaxyx()
    if y < 0 or y >= max_y or x < 0 or x >= max_x:
        return
    w = min(w, max_x - x - 1)
    h = min(h, max_y - y)
    if w < 4 or h < 3:
        return

    b_attr = curses.color_pair(border_pair)
    t_attr = curses.color_pair(_CP_TITLE) | curses.A_BOLD
    # Top rule
    _safe_addstr(stdscr, y, x, "\u256d" + "\u2500" * (w - 2) + "\u256e", b_attr)
    if title and w > 8:
        label = f" {title[: w - 6]} "
        _safe_addstr(stdscr, y, x + 2, label, t_attr)
    if right_title and w > len(title) + len(right_title) + 8:
        rlabel = f" {right_title} "
        _safe_addstr(stdscr, y, x + w - len(rlabel) - 2, rlabel, curses.color_pair(_CP_DIM) | curses.A_DIM)

    # Sides
    for row in range(1, h - 1):
        _safe_addstr(stdscr, y + row, x, "\u2502", b_attr)
        _safe_addstr(stdscr, y + row, x + w - 1, "\u2502", b_attr)

    # Bottom rule
    _safe_addstr(stdscr, y + h - 1, x, "\u2570" + "\u2500" * (w - 2) + "\u256f", b_attr)


def _draw_scrollbar(stdscr: Any, y: int, x: int, height: int, total: int, visible: int, offset: int) -> None:
    """Overlay a slim thumb scrollbar along a panel's right border."""
    import curses

    if total <= visible or height < 2:
        return
    thumb_h = max(1, int(round(height * (visible / float(total)))))
    max_off = max(1, total - visible)
    thumb_pos = int(round((height - thumb_h) * (offset / float(max_off))))
    for i in range(height):
        if thumb_pos <= i < thumb_pos + thumb_h:
            _safe_addstr(stdscr, y + i, x, "\u2503", curses.color_pair(_CP_TITLE) | curses.A_BOLD)
        else:
            _safe_addstr(stdscr, y + i, x, "\u2502", curses.color_pair(_CP_DIM) | curses.A_DIM)


def _draw_header(
    stdscr: Any,
    title: str,
    subtitle: str = "",
    badge: tuple[str, int] | None = None,
) -> int:
    """Draw the top studio banner bar and return the first content row Y."""
    import curses

    max_y, max_x = stdscr.getmaxyx()
    if max_y < 1 or max_x < 2:
        return 0
    hdr_attr = curses.color_pair(_CP_HEADER)
    _safe_addstr(stdscr, 0, 0, " " * (max_x - 1), hdr_attr)
    _safe_addstr(stdscr, 0, 1, f"\u25c8 {title}", hdr_attr | curses.A_BOLD)

    if badge is not None:
        b_text, b_pair = badge
        pill = f" {b_text} "
        if max_x - len(pill) - 2 > len(title) + 5:
            _safe_addstr(
                stdscr,
                0,
                max_x - len(pill) - 2,
                pill,
                curses.color_pair(b_pair) | curses.A_BOLD,
            )

    if subtitle and max_y > 3:
        _safe_addstr(stdscr, 1, 1, subtitle, curses.color_pair(_CP_DIM) | curses.A_DIM)
        return 2
    return 1


def _draw_footer(
    stdscr: Any,
    status_text: str,
    hints: list[tuple[str, str]],
    status_pair: int = _CP_STATUS,
) -> None:
    """Draw a clean 2-line bottom bar: feedback message + styled keycap hints."""
    import curses

    max_y, max_x = stdscr.getmaxyx()
    if max_y < 3 or max_x < 4:
        return
    if status_text:
        _safe_addstr(
            stdscr,
            max_y - 2,
            1,
            status_text,
            curses.color_pair(status_pair) | curses.A_BOLD,
        )
    # Keycap legend on last line
    x = 1
    key_attr = curses.color_pair(_CP_KEY) | curses.A_BOLD
    desc_attr = curses.color_pair(_CP_DIM) | curses.A_DIM
    for key_lbl, desc in hints:
        k_str = f"[{key_lbl}]"
        d_str = f" {desc}  "
        if x + len(k_str) + len(d_str) >= max_x - 1:
            break
        _safe_addstr(stdscr, max_y - 1, x, k_str, key_attr)
        x += len(k_str)
        _safe_addstr(stdscr, max_y - 1, x, d_str, desc_attr)
        x += len(d_str)


def _badge_for_kind(kind: str, label: str) -> tuple[str, int]:
    if kind == "err":
        return f"\u2715 {label}", _CP_BADGE_ERR
    if kind == "warn":
        return f"\u25b2 {label}", _CP_BADGE_WARN
    return f"\u25cf {label}", _CP_BADGE_OK


def _draw_dashboard_right_pane(
    stdscr: Any,
    y: int,
    x: int,
    w: int,
    h: int,
    summary: dict[str, Any],
) -> None:
    """Render the live Active Configuration card on the right half of the main screen."""
    import curses

    _panel(stdscr, y, x, w, h, title="Active Configuration", border_pair=_CP_BORDER)
    inner_x = x + 2
    inner_w = max(4, w - 4)
    row = y + 1
    max_row = y + h - 2

    def put_kv(key: str, val: str, val_attr: int) -> None:
        nonlocal row
        if row > max_row:
            return
        lbl = f"{key:<10}"
        _safe_addstr(stdscr, row, inner_x, lbl, curses.color_pair(_CP_DIM) | curses.A_DIM)
        avail = max(0, inner_w - len(lbl))
        _safe_addstr(stdscr, row, inner_x + len(lbl), truncate_middle(val, avail), val_attr)
        row += 1

    # Readiness status block
    if row <= max_row:
        b_text, b_pair = _badge_for_kind(summary["status_kind"], summary["status_label"])
        _safe_addstr(stdscr, row, inner_x, f" {b_text} ", curses.color_pair(b_pair) | curses.A_BOLD)
        row += 1
    if row <= max_row:
        detail_pair = (
            _CP_ERROR if summary["status_kind"] == "err"
            else (_CP_WARN if summary["status_kind"] == "warn" else _CP_DIM)
        )
        detail_attr = curses.color_pair(detail_pair) | (0 if summary["status_kind"] != "ok" else curses.A_DIM)
        _safe_addstr(stdscr, row, inner_x, summary["status_detail"][:inner_w], detail_attr)
        row += 2

    # Subtle rule
    if row <= max_row:
        _safe_addstr(stdscr, row - 1, inner_x, "\u2500" * inner_w, curses.color_pair(_CP_DIM) | curses.A_DIM)

    put_kv("Scan", summary["scan"], curses.color_pair(_CP_VALUE) | curses.A_BOLD)
    put_kv("Product", summary["product"], curses.color_pair(_CP_HIGHLIGHT))
    put_kv("Mode", summary["mode"], curses.color_pair(_CP_DIM))
    put_kv("Est. Time", summary.get("est_detail", summary.get("est_time", "—")), curses.color_pair(_CP_ON) | curses.A_BOLD)
    put_kv("Map View", summary["view"], curses.color_pair(_CP_VALUE))
    put_kv("Bounds", summary["bounds"], curses.color_pair(_CP_DIM) | curses.A_DIM)

    if row <= max_row:
        row += 1
    if row <= max_row:
        _safe_addstr(stdscr, row, inner_x, "Overlays", curses.color_pair(_CP_SECTION) | curses.A_BOLD)
        row += 1
    if row <= max_row:
        ox = inner_x
        for name, enabled in summary["overlays"]:
            glyph = "\u25cf" if enabled else "\u25cb"
            chip = f"{glyph} {name}  "
            if ox + len(chip) > inner_x + inner_w:
                row += 1
                ox = inner_x
                if row > max_row:
                    break
            attr = (curses.color_pair(_CP_ON) | curses.A_BOLD) if enabled else (curses.color_pair(_CP_OFF) | curses.A_DIM)
            _safe_addstr(stdscr, row, ox, chip, attr)
            ox += len(chip)
        row += 2

    if row <= max_row:
        _safe_addstr(stdscr, row - 1, inner_x, "\u2500" * inner_w, curses.color_pair(_CP_DIM) | curses.A_DIM)
    put_kv("Engine", summary["perf"], curses.color_pair(_CP_DIM))
    put_kv("Outputs", summary["output_dir"], curses.color_pair(_CP_DIM) | curses.A_DIM)
    put_kv("Temp", summary["temp_dir"], curses.color_pair(_CP_DIM) | curses.A_DIM)


def _dashboard_menu(
    stdscr: Any,
    state: TuiState,
    title: str,
    status: str = "",
    start: int = 0,
) -> int:
    """Two-column studio dashboard for the main menu (auto-collapses on narrow terminals)."""
    import curses

    items = list(MAIN_MENU_ITEMS)
    pos = clamp_menu_index(items, start)
    selectable = [i for i, item in enumerate(items) if not is_menu_separator(item)]
    hotkey_to_index = {
        ord("1"): 0,
        ord("2"): 1,
        ord("3"): 2,
        ord("4"): 4,
        ord("5"): 5,
        ord("s"): 6,
        ord("S"): 6,
        ord("6"): 8,
        ord("r"): 9,
        ord("R"): 9,
        ord("7"): 10,
        ord("8"): 11,
        ord("b"): 100,   # Browse recent AWS scans
        ord("p"): 101,   # Quick Region Preset
        ord("t"): 102,   # Center on Active Typhoon
        ord("B"): 103,   # Multi-Product Batch Queue
        ord("w"): 104,   # Live Watch mode
        ord("c"): 105,   # Clear Temp Cache
    }
    summary = build_dashboard_summary(state)

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()

        if state.dirty:
            badge_text, badge_pair = "\u2022 UNSAVED", _CP_BADGE_WARN
        else:
            badge_text, badge_pair = _badge_for_kind(summary["status_kind"], summary["status_label"])
        subtitle = "Keyboard Studio  \u2022  Shares settings with Full GUI"
        top = _draw_header(stdscr, title, subtitle, badge=(badge_text, badge_pair))

        layout = compute_dashboard_layout(max_y, max_x, top=top)
        nav_y = layout["nav_y"]
        nav_x = layout["nav_x"]
        left_w = layout["nav_w"]
        pane_h = layout["nav_h"]

        if layout["mode"] == "stacked":
            sy = layout["summary_y"]
            sx = layout["summary_x"]
            sw = layout["summary_w"]
            sh = layout["summary_h"]
            _panel(
                stdscr,
                sy,
                sx,
                sw,
                sh,
                title="Active Summary",
                right_title=summary.get("est_time", "—"),
                border_pair=_CP_BORDER,
            )
            inner_sw = max(4, sw - 4)
            _safe_addstr(
                stdscr,
                sy + 1,
                sx + 2,
                truncate_middle(f"Product: {summary['product']}  ({summary['mode']})", inner_sw),
                curses.color_pair(_CP_HIGHLIGHT),
            )
            _safe_addstr(
                stdscr,
                sy + 2,
                sx + 2,
                truncate_middle(f"Est. Time: {summary.get('est_detail', summary.get('est_time', '—'))}", inner_sw),
                curses.color_pair(_CP_ON) | curses.A_BOLD,
            )
            _safe_addstr(
                stdscr,
                sy + 3,
                sx + 2,
                truncate_middle(f"Scan: {summary['scan']}  •  {summary['view']}", inner_sw),
                curses.color_pair(_CP_DIM),
            )

        _panel(stdscr, nav_y, nav_x, left_w, pane_h, title="Navigation", border_pair=_CP_BORDER)

        inner_h = max(1, pane_h - 2)
        first = 0
        if pos >= inner_h:
            first = pos - inner_h + 1

        inner_w = max(2, left_w - 2)
        for offset in range(inner_h):
            index = first + offset
            if index >= len(items):
                break
            item = items[index]
            row = nav_y + 1 + offset

            if is_menu_separator(item):
                sec = _MENU_SECTION_HEADERS.get(index, "")
                if sec and inner_w > len(sec) + 5:
                    rule = f" \u2500 {sec} " + "\u2500" * max(0, inner_w - len(sec) - 5)
                    _safe_addstr(stdscr, row, nav_x + 1, rule[:inner_w], curses.color_pair(_CP_SECTION))
                else:
                    rule = " " + "\u2500" * max(0, inner_w - 2)
                    _safe_addstr(stdscr, row, nav_x + 1, rule[:inner_w], curses.color_pair(_CP_DIM) | curses.A_DIM)
                continue

            icon, hotkey = _MENU_DECORATIONS.get(index, (" ", ""))
            is_selected = index == pos
            tag = f"[{hotkey}]" if hotkey else ""
            text_budget = max(0, inner_w - len(tag) - 2)
            if is_selected:
                attr = curses.color_pair(_CP_SELECTED) | curses.A_BOLD
                line = f" \u25b6 {icon} {item}"
                _safe_addstr(stdscr, row, nav_x + 1, " " * inner_w, attr)
                _safe_addstr(stdscr, row, nav_x + 1, line[:text_budget], attr)
                if tag and inner_w > len(tag) + 4:
                    _safe_addstr(stdscr, row, nav_x + 1 + inner_w - len(tag) - 1, tag, attr)
            else:
                line = f"   {icon} {item}"
                row_attr = curses.color_pair(_CP_HIGHLIGHT) if index == 9 else curses.color_pair(_CP_DIM)
                _safe_addstr(stdscr, row, nav_x + 1, line[:text_budget], row_attr)
                if tag and inner_w > len(tag) + 4:
                    _safe_addstr(
                        stdscr,
                        row,
                        nav_x + 1 + inner_w - len(tag) - 1,
                        tag,
                        curses.color_pair(_CP_DIM) | curses.A_DIM,
                    )

        _draw_scrollbar(stdscr, nav_y + 1, nav_x + left_w - 1, inner_h, len(items), inner_h, first)

        if layout["mode"] == "split":
            _draw_dashboard_right_pane(
                stdscr,
                layout["right_y"],
                layout["right_x"],
                layout["right_w"],
                layout["right_h"],
                summary,
            )

        hints = [
            ("\u2191\u2193", "Move"),
            ("\u21b5", "Open"),
            ("b", "Scans"),
            ("p", "Region"),
            ("t", "Storm"),
            ("w", "Watch"),
            ("B", "Batch"),
            ("r", "Run"),
            ("?", "Help"),
            ("q", "Quit"),
        ]
        status_pair = _CP_WARN if state.dirty and not status else _CP_STATUS
        status_line = status or ("Unsaved changes \u2014 press 's' to save." if state.dirty else "")
        _draw_footer(stdscr, status_line, hints, status_pair=status_pair)
        stdscr.refresh()

        key = stdscr.getch()
        if key == curses.KEY_RESIZE:
            _handle_terminal_resize(stdscr)
            continue
        if key in (curses.KEY_UP, ord("k")):
            pos = step_menu_index(items, pos, -1)
            status = ""
        elif key in (curses.KEY_DOWN, ord("j")):
            pos = step_menu_index(items, pos, 1)
            status = ""
        elif key in (curses.KEY_HOME,):
            pos = selectable[0] if selectable else 0
        elif key in (curses.KEY_END,):
            pos = selectable[-1] if selectable else len(items) - 1
        elif key in (curses.KEY_ENTER, ord("\n"), ord("\r"), ord(" ")):
            if not is_menu_separator(items[pos]):
                return pos
        elif key in hotkey_to_index:
            return hotkey_to_index[key]
        elif key in (27, ord("q")):
            return -1
        elif key == ord("?"):
            _show_help(stdscr)


def _menu(
    stdscr: Any,
    title: str,
    items: list[str],
    subtitle: str = "",
    start: int = 0,
    current_value: str | None = None,
    searchable: bool = False,
) -> int:
    """Framed vertical menu with optional live '/' search filter; skips separator rows."""
    import curses

    if not items:
        return -1

    query = ""
    filtering = False
    visible_indices = list(range(len(items)))
    pos_in_view = clamp_menu_index(items, start)

    def rebuild_view(preferred_orig: int | None = None) -> None:
        nonlocal visible_indices, pos_in_view
        q = query.strip().lower()
        if q:
            visible_indices = [
                i for i, it in enumerate(items) if (not is_menu_separator(it)) and q in it.lower()
            ]
        else:
            visible_indices = list(range(len(items)))
        if not visible_indices:
            pos_in_view = 0
            return
        if preferred_orig is not None and preferred_orig in visible_indices:
            pos_in_view = visible_indices.index(preferred_orig)
        else:
            pos_in_view = clamp_menu_index([items[i] for i in visible_indices], 0)

    rebuild_view(start)

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()

        top = _draw_header(stdscr, title, subtitle)
        panel_h = max(5, max_y - top - 2)
        panel_w = max(10, max_x - 2)
        filter_tag = f"filter: {query}" if (filtering or query) else f"{len(visible_indices)} item(s)"
        _panel(stdscr, top, 1, panel_w, panel_h, title=title, right_title=filter_tag)

        inner_w = max(2, panel_w - 2)
        inner_h = max(1, panel_h - 2)

        if not visible_indices:
            _safe_addstr(
                stdscr,
                top + 2,
                4,
                f"No matches for '{query}'. Press Backspace or Esc to clear filter.",
                curses.color_pair(_CP_WARN),
            )
        else:
            first = 0
            if pos_in_view >= inner_h:
                first = pos_in_view - inner_h + 1
            for offset in range(inner_h):
                v_idx = first + offset
                if v_idx >= len(visible_indices):
                    break
                orig_idx = visible_indices[v_idx]
                item = items[orig_idx]
                row = top + 1 + offset
                if is_menu_separator(item):
                    _safe_addstr(stdscr, row, 2, "\u2500" * inner_w, curses.color_pair(_CP_DIM) | curses.A_DIM)
                    continue
                is_selected = v_idx == pos_in_view
                is_current = current_value is not None and item == current_value
                marker = "\u25cf " if is_current else "  "
                if is_selected:
                    attr = curses.color_pair(_CP_SELECTED) | curses.A_BOLD
                    _safe_addstr(stdscr, row, 2, " " * inner_w, attr)
                    _safe_addstr(stdscr, row, 2, f" \u25b6 {marker}{item}"[:inner_w], attr)
                else:
                    attr = (curses.color_pair(_CP_ON) | curses.A_BOLD) if is_current else curses.color_pair(_CP_DIM)
                    _safe_addstr(stdscr, row, 2, f"   {marker}{item}"[:inner_w], attr)

            _draw_scrollbar(stdscr, top + 1, 1 + panel_w - 1, inner_h, len(visible_indices), inner_h, first)

        if filtering:
            status_line = f"Filter: {query}_   (Enter confirm filter, Esc clear)"
            hints = [("Type", "Filter"), ("\u21b5", "Done"), ("Esc", "Clear")]
        else:
            status_line = ""
            hints = [("\u2191\u2193", "Move"), ("\u21b5", "Select")]
            if searchable:
                hints.append(("/", "Filter"))
            hints.extend([("?", "Help"), ("q/Esc", "Back")])
        _draw_footer(stdscr, status_line, hints, status_pair=_CP_HIGHLIGHT)
        stdscr.refresh()

        key = stdscr.getch()
        if key == curses.KEY_RESIZE:
            _handle_terminal_resize(stdscr)
            continue

        if filtering:
            if key in (curses.KEY_ENTER, ord("\n"), ord("\r")):
                filtering = False
            elif key == 27:
                filtering = False
                query = ""
                rebuild_view()
            elif key in (curses.KEY_BACKSPACE, 127, 8):
                query = query[:-1]
                rebuild_view()
            elif 32 <= key <= 126:
                query += chr(key)
                rebuild_view()
            continue

        if searchable and key == ord("/"):
            filtering = True
            continue
        if key in (curses.KEY_UP, ord("k")) and visible_indices:
            view_items = [items[i] for i in visible_indices]
            pos_in_view = step_menu_index(view_items, pos_in_view, -1)
        elif key in (curses.KEY_DOWN, ord("j")) and visible_indices:
            view_items = [items[i] for i in visible_indices]
            pos_in_view = step_menu_index(view_items, pos_in_view, 1)
        elif key in (curses.KEY_PPAGE,) and visible_indices:
            pos_in_view = max(0, pos_in_view - inner_h)
        elif key in (curses.KEY_NPAGE,) and visible_indices:
            pos_in_view = min(len(visible_indices) - 1, pos_in_view + inner_h)
        elif key in (curses.KEY_HOME,) and visible_indices:
            pos_in_view = 0
        elif key in (curses.KEY_END,) and visible_indices:
            pos_in_view = len(visible_indices) - 1
        elif key in (curses.KEY_ENTER, ord("\n"), ord("\r"), ord(" ")):
            if visible_indices:
                orig = visible_indices[pos_in_view]
                if not is_menu_separator(items[orig]):
                    return orig
        elif key in (27, ord("q")):
            if query:
                query = ""
                rebuild_view()
            else:
                return -1
        elif key == ord("?"):
            _show_help(stdscr)


def _show_help(stdscr: Any) -> None:
    """Show the keyboard reference inside a centered rounded modal card."""
    import curses

    lines = [
        ("Navigation & Studio Tools", _CP_SECTION),
        ("  \u2191 / \u2193  or  k / j      Move selection up / down", 0),
        ("  Home / End            Jump to first / last item", 0),
        ("  PgUp / PgDn           Scroll long lists quickly", 0),
        ("  1-8 / s / r           Dashboard shortcuts (save / run)", 0),
        ("  b / p / t             Browse AWS scans / Region preset / Center storm", 0),
        ("  w / B / c             Live Watch / Batch Queue / Clear Temp Cache", 0),
        ("  q or Esc              Go back / cancel", 0),
        ("", 0),
        ("Editing Settings", _CP_SECTION),
        ("  \u25cf ON / \u25cb off          Enter, Space, or \u2190/\u2192 toggles", 0),
        ("  \u25c2 choice \u25b8            \u2190/\u2192 cycles; Enter opens list", 0),
        ("  / inside lists        Filter long option lists by name", 0),
        ("  Text / Numbers        Enter edits (Ctrl+U clears, Esc cancels)", 0),
        ("  s (anywhere)          Save settings immediately", 0),
        ("", 0),
        ("Press any key to close this reference.", _CP_DIM),
    ]
    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        inner_w = max((len(t) for t, _ in lines), default=24) + 6
        width = max(12, min(max_x - 2, max(inner_w, 66)))
        height = max(6, min(max_y - 2, len(lines) + 4))
        y0 = max(0, (max_y - height) // 2)
        x0 = max(0, (max_x - width) // 2)
        _panel(stdscr, y0, x0, width, height, title="Keyboard Reference", right_title="?")
        max_line_w = max(0, width - 4)
        for i, (line, pair_id) in enumerate(lines):
            gy = y0 + 1 + i
            if gy >= y0 + height - 1:
                break
            attr = (curses.color_pair(pair_id) | curses.A_BOLD) if pair_id == _CP_SECTION else (
                curses.color_pair(_CP_DIM) | curses.A_DIM if pair_id == _CP_DIM else 0
            )
            _safe_addstr(stdscr, gy, x0 + 2, line[:max_line_w], attr)
        stdscr.refresh()
        key = stdscr.getch()
        if key != curses.KEY_RESIZE:
            return


def _prompt_line(stdscr: Any, prompt: str, initial: str = "") -> str | None:
    """Read a line of text at the bottom of the screen. Esc cancels (None)."""
    import curses

    buf = list(initial)
    try:
        curses.curs_set(1)
    except curses.error:
        pass
    try:
        while True:
            max_y, max_x = stdscr.getmaxyx()
            if max_y < 2 or max_x < 6:
                return None
            y = max_y - 1
            try:
                stdscr.move(y, 0)
                stdscr.clrtoeol()
            except curses.error:
                pass
            full = f" {prompt}" + "".join(buf)
            avail = max(1, max_x - 2)
            shown = full[-avail:] if len(full) > avail else full
            _safe_addstr(stdscr, y, 0, shown, curses.color_pair(_CP_HIGHLIGHT) | curses.A_BOLD)
            cursor_x = min(len(shown), max_x - 2)
            try:
                stdscr.move(y, max(0, cursor_x))
            except curses.error:
                pass
            stdscr.refresh()
            try:
                ch = stdscr.get_wch()
            except curses.error:
                continue
            if isinstance(ch, str):
                if ch in ("\n", "\r"):
                    return "".join(buf)
                if ch == "\x1b":
                    return None
                if ch in ("\x7f", "\b"):
                    if buf:
                        buf.pop()
                    continue
                if ch == "\x15":  # Ctrl+U clears the line
                    buf.clear()
                    continue
                if ch.isprintable():
                    buf.append(ch)
            else:
                if ch == curses.KEY_RESIZE:
                    continue
                if ch in (curses.KEY_ENTER,):
                    return "".join(buf)
                if ch in (curses.KEY_BACKSPACE, 127, 8):
                    if buf:
                        buf.pop()
    finally:
        try:
            curses.curs_set(0)
        except curses.error:
            pass


def _pick_choice(stdscr: Any, field: Field, current: Any) -> Any:
    start = field.choices.index(current) if current in field.choices else 0
    index = _menu(
        stdscr,
        f"Select: {field.label}",
        field.choices,
        subtitle=field.help or "Pick a value and press Enter",
        start=start,
        current_value=str(current) if current is not None else None,
        searchable=len(field.choices) > 6,
    )
    if index < 0:
        return current
    return field.choices[index]


def _edit_field(stdscr: Any, state: TuiState, field: Field) -> tuple[str, int]:
    """Edit one field in place. Returns ``(status_message, color_pair_id)``."""
    current = state.values.get(field.attr)
    if field.kind == "bool":
        state.values[field.attr] = not bool(current)
        notice = _reconcile_output_quality(state, field.attr)
        if state.values.get(field.attr) != current:
            state.dirty = True
        if notice and not notice.startswith(" ("):
            return notice, _CP_WARN
        val = format_value("bool", state.values[field.attr])
        return f"{field.label}: {val}{notice}", _CP_STATUS
    if field.kind == "choice":
        chosen = _pick_choice(stdscr, field, current)
        notice = ""
        if chosen != current:
            state.values[field.attr] = chosen
            state.dirty = True
            notice = _reconcile_output_quality(state, field.attr)
        return f"{field.label}: {state.values.get(field.attr)}{notice}", _CP_STATUS
    raw = _prompt_line(stdscr, f"{field.label} = ", "" if current is None else str(current))
    if raw is None:
        return "Edit cancelled.", _CP_DIM
    ok, value, error = coerce_value(field.kind, raw, current)
    if not ok:
        return error, _CP_ERROR
    state.values[field.attr] = value
    state.dirty = True
    notice = _reconcile_output_quality(state, field.attr)
    return f"{field.label}: {format_value(field.kind, value)}{notice}", _CP_STATUS


def _settings_screen(stdscr: Any, state: TuiState, title: str, fields: list[Field]) -> None:
    import curses

    if not fields:
        return
    pos = 0
    status = ""
    status_pair = _CP_STATUS

    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()

        badge = ("UNSAVED", _CP_BADGE_WARN) if state.dirty else ("SAVED", _CP_BADGE_OK)
        top = _draw_header(stdscr, title, "Edit settings below \u2022 Press 's' to save anytime", badge=badge)

        show_inspector = max_y >= 16
        inspector_h = 4 if show_inspector else 0
        table_h = max(5, max_y - top - 2 - inspector_h)
        panel_w = max(10, max_x - 2)

        _panel(
            stdscr,
            top,
            1,
            panel_w,
            table_h,
            title=title,
            right_title=f"{pos + 1}/{len(fields)}",
        )

        # Table header inside card
        inner_w = max(4, panel_w - 2)
        natural_label_w = max((len(f.label) for f in fields), default=12) + 2
        label_width = max(12, min(36, natural_label_w, max(12, inner_w // 2)))
        val_x = 4 + label_width + 1
        max_val_w = max(0, (1 + panel_w - 2) - val_x)

        has_table_hdr = table_h >= 6
        if has_table_hdr:
            _safe_addstr(
                stdscr,
                top + 1,
                4,
                f"{'SETTING':<{label_width}}",
                curses.color_pair(_CP_SECTION) | curses.A_BOLD,
            )
            if max_val_w > 4:
                _safe_addstr(stdscr, top + 1, val_x, "VALUE", curses.color_pair(_CP_SECTION) | curses.A_BOLD)
            _safe_addstr(
                stdscr,
                top + 2,
                2,
                " " + "\u2500" * max(0, inner_w - 2),
                curses.color_pair(_CP_DIM) | curses.A_DIM,
            )
            list_top = top + 3
            visible = max(1, table_h - 4)
        else:
            list_top = top + 1
            visible = max(1, table_h - 2)

        first = 0
        if pos >= visible:
            first = pos - visible + 1

        for offset in range(visible):
            index = first + offset
            if index >= len(fields):
                break
            field = fields[index]
            raw_val = state.values.get(field.attr)
            display_val = format_field_display(field, raw_val)
            is_selected = index == pos

            if field.kind == "bool":
                val_attr = (curses.color_pair(_CP_ON) | curses.A_BOLD) if raw_val else (
                    curses.color_pair(_CP_OFF) | curses.A_DIM
                )
            elif field.kind == "choice":
                val_attr = curses.color_pair(_CP_HIGHLIGHT)
            else:
                val_attr = curses.color_pair(_CP_VALUE)

            row = list_top + offset
            label_display = f"{field.label[:label_width]:<{label_width}}"
            value_part = truncate_middle(display_val, max_val_w)

            if is_selected:
                sel_attr = curses.color_pair(_CP_SELECTED) | curses.A_BOLD
                _safe_addstr(stdscr, row, 2, " " * inner_w, sel_attr)
                _safe_addstr(stdscr, row, 2, f" \u25b6 {label_display}", sel_attr)
                if max_val_w > 0:
                    _safe_addstr(stdscr, row, val_x, value_part, sel_attr)
            else:
                _safe_addstr(stdscr, row, 2, f"   {label_display}", curses.color_pair(_CP_DIM))
                if max_val_w > 0:
                    _safe_addstr(stdscr, row, val_x, value_part, val_attr)

        _draw_scrollbar(stdscr, list_top, 1 + panel_w - 1, visible, len(fields), visible, first)

        # Field Inspector card
        if show_inspector:
            insp_y = top + table_h
            focused = fields[pos]
            kind_tag = focused.kind.upper()
            _panel(stdscr, insp_y, 1, panel_w, inspector_h, title=f"Inspector: {focused.label}", right_title=kind_tag)
            hint_text = format_field_hint(focused)
            hint_w = max(4, panel_w - 4)
            _safe_addstr(stdscr, insp_y + 1, 3, hint_text[:hint_w], curses.color_pair(_CP_DIM))
            if len(hint_text) > hint_w and inspector_h >= 4:
                _safe_addstr(stdscr, insp_y + 2, 3, hint_text[hint_w : hint_w * 2], curses.color_pair(_CP_DIM) | curses.A_DIM)

        hints = [
            ("\u2191\u2193", "Move"),
            ("\u21b5", "Edit"),
            ("\u2190\u2192", "Cycle"),
            ("s", "Save"),
            ("?", "Help"),
            ("q/Esc", "Back"),
        ]
        _draw_footer(stdscr, status, hints, status_pair=status_pair)
        stdscr.refresh()

        key = stdscr.getch()
        if key == curses.KEY_RESIZE:
            _handle_terminal_resize(stdscr)
            continue
        if key in (curses.KEY_UP, ord("k")):
            pos = (pos - 1) % len(fields)
            status = ""
        elif key in (curses.KEY_DOWN, ord("j")):
            pos = (pos + 1) % len(fields)
            status = ""
        elif key in (curses.KEY_PPAGE,):
            pos = max(0, pos - visible)
            status = ""
        elif key in (curses.KEY_NPAGE,):
            pos = min(len(fields) - 1, pos + visible)
            status = ""
        elif key in (curses.KEY_HOME,):
            pos = 0
            status = ""
        elif key in (curses.KEY_END,):
            pos = len(fields) - 1
            status = ""
        elif key in (ord("s"), ord("S")):
            status = state.save()
            status_pair = _CP_STATUS if status.startswith("Saved") else _CP_ERROR
        elif key in (curses.KEY_LEFT, curses.KEY_RIGHT):
            field = fields[pos]
            if field.kind == "bool":
                prev = bool(state.values.get(field.attr))
                state.values[field.attr] = not prev
                notice = _reconcile_output_quality(state, field.attr)
                if bool(state.values.get(field.attr)) != prev:
                    state.dirty = True
                if notice and not notice.startswith(" ("):
                    status, status_pair = notice, _CP_WARN
                else:
                    status = f"{field.label}: {format_value('bool', state.values[field.attr])}{notice}"
                    status_pair = _CP_STATUS
            elif field.kind == "choice":
                direction = 1 if key == curses.KEY_RIGHT else -1
                state.values[field.attr] = cycle_choice(
                    field.choices, state.values.get(field.attr), direction
                )
                state.dirty = True
                notice = _reconcile_output_quality(state, field.attr)
                status = f"{field.label}: {state.values[field.attr]}{notice}"
                status_pair = _CP_STATUS
        elif key in (curses.KEY_ENTER, ord("\n"), ord("\r"), ord(" ")):
            status, status_pair = _edit_field(stdscr, state, fields[pos])
        elif key in (27, ord("q")):
            return
        elif key == ord("?"):
            _show_help(stdscr)


def apply_region_preset_to_state(state: TuiState, preset_name: str) -> str:
    """Apply a named region preset from ``AREA_PRESETS`` / Full Disk to ``state``."""
    proc = state.processor
    if preset_name == getattr(proc, "AREA_PRESET_FULL_DISK", "Full Disk (native)"):
        state.values["map_view"] = "native"
        state.values["zoom_earth_style"] = False
        state.dirty = True
        return "Switched to Full Disk (native)."
    presets = getattr(proc, "AREA_PRESETS", {})
    if preset_name in presets:
        min_lat, max_lat, min_lon, max_lon = presets[preset_name]
        state.values["map_view"] = "flat"
        state.values["flat_min_lat"] = float(min_lat)
        state.values["flat_max_lat"] = float(max_lat)
        state.values["flat_min_lon"] = float(min_lon)
        state.values["flat_max_lon"] = float(max_lon)
        state.dirty = True
        return f"Region set to {preset_name} (lat {min_lat:g}..{max_lat:g}, lon {min_lon:g}..{max_lon:g})."
    return f"Unknown region preset: {preset_name}"


def _browse_recent_scans(stdscr: Any, state: TuiState) -> str:
    proc = state.processor
    sat_id = proc.sat_id_from_himawari_source(state.values.get("user_url"))
    try:
        choices = proc.find_recent_fldk_scan_choices(sat_id=sat_id, limit=24)
    except Exception as exc:  # noqa: BLE001
        return f"Could not load recent AWS scans: {exc}"
    if not choices:
        return "No recent FLDK scans found on NOAA AWS."
    labels = [c.label for c in choices]
    idx = _menu(
        stdscr,
        f"Browse Recent {sat_id} Scans",
        labels,
        subtitle="Select a scan timestamp ('/' to filter)",
        searchable=True,
    )
    if idx < 0:
        return "Scan selection cancelled."
    chosen = choices[idx]
    state.values["user_url"] = chosen.url
    state.dirty = True
    return f"Selected scan {chosen.timestamp}."


def _pick_region_preset(stdscr: Any, state: TuiState) -> str:
    proc = state.processor
    names = [
        getattr(proc, "AREA_PRESET_FULL_DISK", "Full Disk (native)"),
        *list(getattr(proc, "AREA_PRESETS", {}).keys()),
    ]
    idx = _menu(
        stdscr,
        "Quick Region Presets",
        names,
        subtitle="Pick a named coverage region ('/' to filter)",
        searchable=True,
    )
    if idx < 0:
        return "Region preset cancelled."
    return apply_region_preset_to_state(state, names[idx])


def _center_on_typhoon_tui(state: TuiState) -> str:
    proc = state.processor
    try:
        updated, summary = proc.center_config_on_active_typhoon(state.build_config())
    except Exception as exc:  # noqa: BLE001
        return f"Storm center: {exc}"
    state.values.update(updated.__dict__)
    state.dirty = True
    return summary


def _console_progress(message: str, current: int | None, total: int | None) -> None:
    bar = format_progress_bar(current, total)
    if bar:
        print(f"  {bar}  {message}", flush=True)
    else:
        print(f"  {message}", flush=True)


def run_batch_products(state: TuiState, products: list[str], regions: list[str] | None = None) -> None:
    proc = state.processor
    state.apply_output_temp()
    cfg = state.build_config()
    jobs = proc.himawari_batch.build_product_batch_jobs(
        products,
        regions=regions,
        area_presets=proc.AREA_PRESETS,
    )
    est_sec: float | None = None
    try:
        est = proc.estimate_batch_time(cfg, jobs, temp_dir=state.temp_dir)
        est_sec = est.total_seconds
        print(f"Estimated total batch time: {est.format_breakdown()}")
    except Exception:
        pass
    eta = proc.ProgressEtaEstimator()
    eta.start_run(estimated_total_seconds=est_sec)

    def batch_progress(message: str, current: int | None, total: int | None) -> None:
        text = eta.format_live_eta(message, current, total)
        bar = format_progress_bar(current, total)
        suffix = f" ({text})" if text else ""
        if bar:
            print(f"  {bar}  {message}{suffix}", flush=True)
        else:
            print(f"  {message}{suffix}", flush=True)

    print(f"Starting batch render of {len(jobs)} job(s)...\n")
    res = proc.run_batch_render(cfg, jobs, progress=batch_progress)
    print(f"\nBatch finished: {len(res.outputs)} output(s), {len(res.errors)} error(s).")
    for out in res.outputs:
        print(f"  {out}")
    for lbl, err in res.errors:
        print(f"  [ERROR] {lbl}: {err}")


def run_watch_live(
    state: TuiState,
    interval_minutes: int = 10,
    set_wallpaper: bool = False,
    rolling: bool = False,
) -> None:
    proc = state.processor
    state.apply_output_temp()
    cfg = state.build_config()
    opts = proc.himawari_watch.WatchOptions(
        poll_interval_seconds=max(60, int(interval_minutes) * 60),
        max_iterations=0,
        set_wallpaper=set_wallpaper,
        rolling_timelapse=rolling,
        sat_id=proc.sat_id_from_himawari_source(cfg.user_url),
    )
    print(f"Live Watch started (poll every {interval_minutes} min). Press Ctrl+C to stop.\n")
    try:
        outs = proc.run_watch_mode(cfg, options=opts, progress=_console_progress)
        print(f"\nLive Watch ended ({len(outs)} scan(s) rendered).")
    except KeyboardInterrupt:
        print("\nLive Watch stopped by user.")


def _folders_screen(stdscr: Any, state: TuiState) -> None:
    last_pos = 0
    while True:
        cache_stats = state.processor.inspect_temp_cache(state.temp_dir)
        items = [
            f"Output folder: {state.output_dir}",
            f"Temp folder:   {state.temp_dir}",
            f"Clear temp cache ({cache_stats.format_summary()})",
            "\u2500" * 40,
            "Back",
        ]
        index = _menu(
            stdscr,
            "Output & Temp Folders",
            items,
            subtitle="Choose local non-cloud folders or clear cached segments",
            start=last_pos,
        )
        if index in (-1, 4):
            return
        last_pos = index
        if index == 0:
            raw = _prompt_line(stdscr, "Output folder = ", str(state.output_dir))
            if raw is not None and raw.strip():
                state.output_dir = Path(raw.strip()).expanduser()
                state.dirty = True
        elif index == 1:
            raw = _prompt_line(stdscr, "Temp folder = ", str(state.temp_dir))
            if raw is not None and raw.strip():
                state.temp_dir = Path(raw.strip()).expanduser()
                state.dirty = True
        elif index == 2:
            if cache_stats.file_count > 0 and _confirm(
                stdscr,
                f"Delete {cache_stats.file_count:,} cached file(s) in temp?",
            ):
                state.processor.clear_temp_cache(state.temp_dir)


def _review_screen(stdscr: Any, state: TuiState) -> None:
    """Framed scrollable overview of readiness status and all active settings."""
    import curses

    summary = build_dashboard_summary(state)
    lines: list[tuple[str, int]] = []
    lines.append((f"  Status: {summary['status_label']} \u2014 {summary['status_detail']}", _CP_STATUS if summary["status_kind"] == "ok" else (_CP_WARN if summary["status_kind"] == "warn" else _CP_ERROR)))
    lines.append((f"  Estimated time: {summary.get('est_detail', summary.get('est_time', '—'))}", _CP_ON))
    lines.append((f"  Output folder: {state.output_dir}", _CP_VALUE))
    lines.append((f"  Temp folder:   {state.temp_dir}", _CP_VALUE))
    lines.append(("", 0))

    for label, fields in state.screens:
        lines.append((f"  \u2500 {label} " + "\u2500" * max(0, 42 - len(label)), _CP_SECTION))
        for field in fields:
            if field.attr not in state.values:
                continue
            val = state.values[field.attr]
            if isinstance(val, bool):
                display = format_value("bool", val)
                attr = _CP_ON if val else _CP_OFF
            elif field.kind == "choice":
                display = str(val)
                attr = _CP_HIGHLIGHT
            else:
                display = format_value(field.kind, val)
                attr = _CP_VALUE
            lines.append((f"    {field.label:<34}  {display}", attr))
        lines.append(("", 0))

    known = {field.attr for _, fields in state.screens for field in fields}
    extras = [k for k in sorted(state.values.keys()) if k not in known]
    if extras:
        lines.append(("  \u2500 Other settings " + "\u2500" * 28, _CP_SECTION))
        for key in extras:
            val = state.values[key]
            display = format_value("bool", val) if isinstance(val, bool) else str(val)
            lines.append((f"    {key:<34}  {display}", 0))

    pos = 0
    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()

        top = _draw_header(stdscr, "All Settings Review", "Full configuration snapshot")
        panel_h = max(5, max_y - top - 2)
        panel_w = max(10, max_x - 2)
        body = max(1, panel_h - 2)
        max_pos = max(0, len(lines) - body)
        pos = min(pos, max_pos)
        pct = 100 if max_pos == 0 else int(round((pos / float(max_pos)) * 100))
        _panel(stdscr, top, 1, panel_w, panel_h, title="Configuration Summary", right_title=f"{pct}%")

        inner_w = max(4, panel_w - 2)
        for offset in range(body):
            index = pos + offset
            if index >= len(lines):
                break
            text, attr = lines[index]
            pair = curses.color_pair(attr) if attr else 0
            if attr == _CP_SECTION:
                pair |= curses.A_BOLD
            _safe_addstr(stdscr, top + 1 + offset, 2, text[:inner_w], pair)

        _draw_scrollbar(stdscr, top + 1, 1 + panel_w - 1, body, len(lines), body, pos)

        hints = [
            ("\u2191\u2193", "Scroll"),
            ("PgUp/PgDn", "Page"),
            ("Home/End", "Jump"),
            ("q/Esc", "Back"),
        ]
        _draw_footer(
            stdscr,
            f"Lines {min(len(lines), pos + 1)}-{min(len(lines), pos + body)} of {len(lines)}",
            hints,
            status_pair=_CP_DIM,
        )
        stdscr.refresh()
        key = stdscr.getch()
        if key == curses.KEY_RESIZE:
            _handle_terminal_resize(stdscr)
            continue
        if key in (curses.KEY_UP, ord("k")):
            pos = max(0, pos - 1)
        elif key in (curses.KEY_DOWN, ord("j")):
            pos = min(max_pos, pos + 1)
        elif key in (curses.KEY_NPAGE,):
            pos = min(max_pos, pos + body)
        elif key in (curses.KEY_PPAGE,):
            pos = max(0, pos - body)
        elif key in (curses.KEY_HOME,):
            pos = 0
        elif key in (curses.KEY_END,):
            pos = max_pos
        elif key in (27, ord("q")):
            return


def _confirm(stdscr: Any, question: str) -> bool:
    """Centered rounded confirmation dialog with Yes / No pill buttons."""
    import curses

    choice = 1  # default to No for safety
    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        width = max(28, min(max_x - 4, max(len(question) + 8, 48)))
        height = 7
        y0 = max(0, (max_y - height) // 2)
        x0 = max(0, (max_x - width) // 2)
        _panel(stdscr, y0, x0, width, height, title="Confirm", border_pair=_CP_WARN)
        q_w = max(4, width - 6)
        _safe_addstr(stdscr, y0 + 2, x0 + 3, question[:q_w], curses.color_pair(_CP_DIM) | curses.A_BOLD)

        yes_btn = "  Yes  "
        no_btn = "  No   "
        btn_y = y0 + 4
        gap = 4
        total_btn_w = len(yes_btn) + gap + len(no_btn)
        bx = x0 + max(2, (width - total_btn_w) // 2)
        yes_attr = (
            curses.color_pair(_CP_SELECTED) | curses.A_BOLD
            if choice == 0
            else curses.color_pair(_CP_DIM)
        )
        no_attr = (
            curses.color_pair(_CP_SELECTED) | curses.A_BOLD
            if choice == 1
            else curses.color_pair(_CP_DIM)
        )
        _safe_addstr(stdscr, btn_y, bx, yes_btn, yes_attr)
        _safe_addstr(stdscr, btn_y, bx + len(yes_btn) + gap, no_btn, no_attr)
        _draw_footer(stdscr, "", [("\u2190\u2192", "Choose"), ("y/n", "Quick answer"), ("\u21b5", "Confirm"), ("Esc", "Cancel")])
        stdscr.refresh()

        key = stdscr.getch()
        if key == curses.KEY_RESIZE:
            _handle_terminal_resize(stdscr)
            continue
        if key in (curses.KEY_LEFT, curses.KEY_RIGHT, curses.KEY_UP, curses.KEY_DOWN, ord("\t"), ord("h"), ord("l")):
            choice = 1 - choice
        elif key in (ord("y"), ord("Y")):
            return True
        elif key in (ord("n"), ord("N"), 27, ord("q")):
            return False
        elif key in (curses.KEY_ENTER, ord("\n"), ord("\r"), ord(" ")):
            return choice == 0


def _run_external(stdscr: Any, action: Callable[[], None]) -> None:
    """Leave curses, run a console action, then wait and resume curses."""
    import curses

    curses.def_prog_mode()
    curses.endwin()
    rule = "\u2500" * terminal_columns()
    print("\n" + rule)
    try:
        action()
    except Exception as exc:  # noqa: BLE001
        print(f"\nError: {exc}")
    print(rule)
    try:
        input("\nPress Enter to return to the TUI...")
    except (EOFError, KeyboardInterrupt):
        pass
    curses.reset_prog_mode()
    stdscr.refresh()


def _main_loop(stdscr: Any, state: TuiState) -> None:
    import curses

    try:
        curses.curs_set(0)
    except curses.error:
        pass
    stdscr.keypad(True)
    _init_colors()

    title = state.processor.app_version_label()
    status = ""
    last_index = 0
    while True:
        index = _dashboard_menu(stdscr, state, title, status=status, start=last_index)
        status = ""
        if index in (-1, 13):  # Esc/q or Quit
            if state.dirty and _confirm(stdscr, "Save unsaved changes before quitting?"):
                status = state.save()
            return
        last_index = index
        if index == 0:
            _settings_screen(stdscr, state, "Source & Output", state.screens[0][1])
        elif index == 1:
            _settings_screen(stdscr, state, "Map & Overlays", state.screens[1][1])
        elif index == 2:
            _settings_screen(stdscr, state, "Processing & Performance", state.screens[2][1])
        elif index == 4:
            _folders_screen(stdscr, state)
        elif index == 5:
            _review_screen(stdscr, state)
        elif index == 6:
            status = state.save()
        elif index == 8:
            _run_external(stdscr, lambda: run_environment_check(state))
        elif index == 9:
            if state.dirty:
                state.save()
            _run_external(stdscr, lambda: run_processing(state))
        elif index == 10:
            if _confirm(stdscr, "Render all 3 True Color styles (disk, flat, Zoom Earth)?"):
                if state.dirty:
                    state.save()
                _run_external(stdscr, lambda: run_true_color_styles(state))
        elif index == 11:
            if _confirm(stdscr, "Download and install the latest code from GitHub main?"):
                _run_external(stdscr, lambda: run_self_update(state))
        elif index == 100:
            status = _browse_recent_scans(stdscr, state)
        elif index == 101:
            status = _pick_region_preset(stdscr, state)
        elif index == 102:
            status = _center_on_typhoon_tui(state)
        elif index == 103:
            raw = _prompt_line(
                stdscr,
                "Batch products (comma-separated) = ",
                f"{state.values.get('composite_choice', 'True Color Reproduction Image')}, B13 (Infrared Window)",
            )
            if raw:
                prods = [p.strip() for p in raw.split(",") if p.strip() in state.processor.COMPOSITE_BANDS]
                if prods:
                    if state.dirty:
                        state.save()
                    _run_external(stdscr, lambda: run_batch_products(state, prods))
                else:
                    status = "No recognized product names entered."
        elif index == 104:
            raw_min = _prompt_line(stdscr, "Watch poll interval (minutes) = ", "10")
            if raw_min is not None:
                try:
                    mins = max(1, int(raw_min.strip() or "10"))
                except ValueError:
                    mins = 10
                wp = _confirm(stdscr, "Auto-update desktop wallpaper on each new scan?")
                rolling = _confirm(stdscr, "Build a rolling timelapse from watched frames?")
                if state.dirty:
                    state.save()
                _run_external(stdscr, lambda: run_watch_live(state, interval_minutes=mins, set_wallpaper=wp, rolling=rolling))
        elif index == 105:
            stats = state.processor.inspect_temp_cache(state.temp_dir)
            if stats.file_count == 0:
                status = "Temp cache is already empty."
            elif _confirm(stdscr, f"Clear {stats.file_count:,} cached file(s) ({stats.format_summary()})?"):
                removed, freed = state.processor.clear_temp_cache(state.temp_dir)
                status = f"Cleared {removed:,} file(s) ({freed / (1024**2):.1f} MiB freed)."


# ---------------------------------------------------------------------------
# Entry points and graceful fallback.
# ---------------------------------------------------------------------------
def _fallback_to_cli(processor: Any) -> int:
    print("The curses text interface is unavailable; using the simple text menu instead.")
    try:
        import himawari_cli  # noqa: WPS433
    except Exception as exc:  # noqa: BLE001
        print(f"Could not load the command-line fallback: {exc}")
        print("You can run it directly with:  python himawari_cli.py --menu")
        return 1
    loaded = processor.load_gui_settings()
    if loaded:
        config, output_dir, temp_dir = loaded
        processor.OUTPUT_DIR = Path(output_dir)
        processor.TEMP_DIR = Path(temp_dir)
    else:
        config = processor.default_config()
    return himawari_cli.interactive_menu(config)


def launch_tui(processor: Any) -> int:
    try:
        import curses
    except Exception:  # noqa: BLE001 - e.g. Windows without windows-curses
        return _fallback_to_cli(processor)

    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return _fallback_to_cli(processor)

    # Make Esc respond immediately instead of curses's default 1-second delay.
    os.environ.setdefault("ESCDELAY", "25")

    state = TuiState(processor)
    try:
        curses.wrapper(_main_loop, state)
    except Exception as exc:  # noqa: BLE001 - terminal too small, no color, etc.
        print(f"The text interface could not start ({exc}).")
        return _fallback_to_cli(processor)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Terminal (text) interface for the Himawari-8/9 low-RAM processor.",
    )
    parser.add_argument(
        "--no-tui",
        action="store_true",
        help="Skip curses and use the simple command-line menu directly.",
    )
    args = parser.parse_args(argv)

    processor = load_processor()
    if args.no_tui:
        return _fallback_to_cli(processor)
    return launch_tui(processor)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        raise SystemExit(130)
