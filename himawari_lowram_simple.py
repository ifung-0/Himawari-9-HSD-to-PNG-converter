#!/usr/bin/env python3
"""Himawari-8/9 Low-RAM Processor — Simple edition.

This is the streamlined front-end to the same low-RAM processing engine.
It is meant for people who just want a picture or animation: pick a scan, pick a
product, optionally turn labels, borders, or typhoon tracks on, and click Start.

What's kept (vs the full GUI):
  * Source: URL, Latest FLDK, Choose Scan, Local Files (plus drag-and-drop).
  * Product (band/composite) and Timelapse timing (hours back / interval / fps).
  * Options: a single Map Style chooser (Native round disk / Standard flat map /
    Zoom Earth-style flat map), Labels, Coastline & borders, and Typhoon tracks
    with live colour swatches, Output quality preset, and Flat-map region bounds.
  * Header & bottom action toolbar (Quick Look, 3 TC Styles, Pick Region, Test
    Data Host, Check Env, Quick Fix, Auto Fix, Open Outputs, Open Last, Copy
    Paths/Log/Error/Settings, Update App, Help).
  * Advanced tab: Performance & memory limits (download workers, Dask workers +
    chunk size, RAM limit, Max PNG Pixels, Max Flat-Map Pixels, interpolation,
    Safe/Balanced/Best presets, GPU toggle).

What's locked (forced, not shown):
  * Satellite layer = standard.
  * Auto-download missing satellite files = ON (always).
  * Write metadata sidecar = OFF (always).
  * Night fallback, crosshair, night boundary, overlay theme, segment-aware
    downloads, quality fallback, delete timelapse frames, image format, output
    template, and folders — all use safe defaults.

The simple GUI saves its own settings file (himawari_simple_settings.json) so it
does not collide with the full GUI's settings.

Launch:
    python himawari_lowram_simple.py
"""

from __future__ import annotations

import json
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

# Locate and import the processor engine. The canonical file is
# ``himawari_lowram_processor.py``; some older/renamed installs ship it as
# ``himawari_lowram_processor_claude.py``. The Simple GUI is a thin front-end
# that imports the full engine, so the two files must sit together.
import importlib.util  # noqa: E402

_HERE = Path(__file__).resolve().parent
_PROCESSOR_IMPORT_NAME = "himawari_lowram_processor"
_PROCESSOR_FILENAMES = (
    "himawari_lowram_processor.py",
    "himawari_lowram_processor_claude.py",
)


def _candidate_dirs() -> list[Path]:
    """Folders to search for the processor file, most likely first."""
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


def _find_processor_module() -> Path | None:
    """Return the path to the processor .py (preferred name first)."""
    for directory in _candidate_dirs():
        for filename in _PROCESSOR_FILENAMES:
            candidate = directory / filename
            try:
                if candidate.is_file():
                    return candidate
            except OSError:
                continue
    return None


_processor_path = _find_processor_module()
if _processor_path is None:
    searched = "\n".join(f"  - {d}" for d in _candidate_dirs())
    print(
        "ERROR: could not find the processor engine "
        f"('{_PROCESSOR_FILENAMES[0]}' or '{_PROCESSOR_FILENAMES[1]}').\n"
        "The Simple GUI is a front-end that needs the main processor file next to it.\n"
        "Please copy both files into the same folder and run again. Looked in:\n"
        f"{searched}\n",
        file=sys.stderr,
    )
    raise SystemExit(1)

_processor_dir = str(_processor_path.parent)
if _processor_dir not in sys.path:
    sys.path.insert(0, _processor_dir)

if _PROCESSOR_IMPORT_NAME not in sys.modules:
    _spec = importlib.util.spec_from_file_location(_PROCESSOR_IMPORT_NAME, _processor_path)
    if _spec is None or _spec.loader is None:
        print(f"ERROR: could not load the processor module from {_processor_path}.", file=sys.stderr)
        raise SystemExit(1)
    _module = importlib.util.module_from_spec(_spec)
    sys.modules[_PROCESSOR_IMPORT_NAME] = _module
    _spec.loader.exec_module(_module)

import himawari_lowram_processor as h  # noqa: E402

from himawari_lowram_processor import (  # noqa: E402
    APP_DISPLAY_NAME,
    APP_VERSION,
    COMPOSITE_BANDS,
    DASK_CHUNK_CHOICES,
    FLAT_MAX_LAT,
    FLAT_MAX_LON,
    FLAT_MIN_LAT,
    FLAT_MIN_LON,
    FLAT_RESOLUTION_DEG,
    MAP_LABEL_COLOR,
    MAP_LABEL_SIZE,
    ProcessorConfig,
    default_config,
)

# A separate settings file so the simple GUI never clobbers the full GUI's
# saved settings (the two have different option sets).
SIMPLE_SETTINGS_FILE = h.PROJECT_DIR / "himawari_simple_settings.json"
SIMPLE_SETTINGS_SCHEMA_VERSION = 1
SIMPLE_QUALITY_NAMES = tuple(name for name, _deg in h.OUTPUT_QUALITY_LEVELS)


def _valid_simple_quality(quality: object, flat_resolution_deg: object = FLAT_RESOLUTION_DEG) -> str:
    """Return a guaranteed named preset from ``OUTPUT_QUALITY_LEVELS``."""
    candidate = str(quality or "").strip()
    if candidate in SIMPLE_QUALITY_NAMES:
        return candidate
    try:
        target_deg = float(flat_resolution_deg)
    except (TypeError, ValueError):
        target_deg = FLAT_RESOLUTION_DEG
    matched = h.output_quality_for_resolution(target_deg)
    if matched in SIMPLE_QUALITY_NAMES:
        return matched
    # Pick the closest named preset if flat_resolution_deg was budget-adjusted.
    if h.OUTPUT_QUALITY_LEVELS:
        closest_name, _closest_deg = min(
            h.OUTPUT_QUALITY_LEVELS,
            key=lambda pair: abs(float(pair[1]) - target_deg),
        )
        return closest_name
    return "Standard"


def _simple_default_config() -> ProcessorConfig:
    """The locked defaults the simple GUI forces on top of editable fields."""
    cfg = default_config()
    cfg = h.replace(cfg, satellite_layer_mode="standard")
    cfg = h.replace(cfg, auto_download=True)
    cfg = h.replace(cfg, write_metadata_sidecar=False)
    # Default to the native round full-disk satellite image. The flat map is
    # selectable via the Map style radio in the Options card.
    cfg = h.replace(cfg, map_view="native")
    cfg = h.replace(cfg, zoom_earth_style=False)
    return cfg


def _load_simple_settings() -> ProcessorConfig:
    try:
        text = SIMPLE_SETTINGS_FILE.read_text(encoding="utf-8")
        data = json.loads(text)
    except Exception:
        return _simple_default_config()
    raw = data.get("config", {}) if isinstance(data, dict) else {}
    if not isinstance(raw, dict):
        return _simple_default_config()
    base = _simple_default_config().__dict__.copy()
    allowed = {
        "user_url",
        "mode",
        "composite_choice",
        "hours_back",
        "interval_minutes",
        "fps",
        "timelapse_format",
        "map_view",
        "zoom_earth_style",
        "add_map_labels",
        "map_label_color",
        "map_label_size",
        "add_border_lines",
        "border_line_color",
        "border_line_width",
        "flat_resolution_deg",
        "output_quality",
        "add_typhoon_tracks",
        "typhoon_track_color",
        "typhoon_data_source",
        "download_workers",
        "dask_num_workers",
        "dask_chunk_size",
        "ram_limit_gb",
        "max_safe_png_pixels",
        "max_flat_map_pixels",
        "flat_map_interpolation",
        "gpu_acceleration",
        "flat_min_lat",
        "flat_max_lat",
        "flat_min_lon",
        "flat_max_lon",
        "image_format",
        "add_timestamp_hud",
        "ir_colormap",
        "add_ir_colorbar",
    }
    for key, value in raw.items():
        if key in allowed:
            base[key] = value

    # Normalize map_view + zoom_earth_style consistency (native cannot have zoom_earth_style=True).
    if h.normalized_map_view(str(base.get("map_view", "native"))) == "native":
        base["map_view"] = "native"
        base["zoom_earth_style"] = False

    # Auto-disable saved GPU acceleration if CuPy / CUDA is unavailable on this machine.
    if bool(base.get("gpu_acceleration", False)) and not h.gpu_support_status().ok:
        base["gpu_acceleration"] = False

    base["output_quality"] = _valid_simple_quality(
        base.get("output_quality"),
        base.get("flat_resolution_deg", FLAT_RESOLUTION_DEG),
    )

    try:
        cfg = ProcessorConfig(**base)
        cfg = h.replace(cfg, satellite_layer_mode="standard")
        cfg = h.replace(cfg, auto_download=True)
        cfg = h.replace(cfg, write_metadata_sidecar=False)
        return cfg
    except Exception:
        return _simple_default_config()


def _save_simple_settings(config: ProcessorConfig) -> None:
    payload = {
        "schema_version": SIMPLE_SETTINGS_SCHEMA_VERSION,
        "app_version": APP_VERSION,
        "config": config.__dict__.copy(),
    }
    try:
        h.write_json_file(SIMPLE_SETTINGS_FILE, payload)
    except Exception:
        pass


class HimawariSimpleApp(h.HimawariProcessorApp):
    """A streamlined front-end to the same low-RAM processing engine.

    Everything heavy (download, Satpy, true-color enhancement, basemap blend,
    timelapse assembly, progress polling, worker thread, clean resource release)
    is inherited unchanged from ``HimawariProcessorApp``. Only the interface and
    config-persistence seams are overridden.
    """

    # ---- initial settings: read the simple GUI's own file -------------------
    def _load_initial_settings(self) -> tuple[ProcessorConfig, "Path | None", "Path | None"]:
        config = _load_simple_settings()
        self._flat_pixels_default = str(int(getattr(config, "max_flat_map_pixels", 0) or 0))
        self._flat_interp_default = str(getattr(config, "flat_map_interpolation", "bilinear") or "bilinear")
        self._initial_zoom = bool(getattr(config, "zoom_earth_style", False))
        self._initial_native = h.normalized_map_view(getattr(config, "map_view", "native")) == "native"
        self._initial_quality = _valid_simple_quality(
            getattr(config, "output_quality", ""),
            getattr(config, "flat_resolution_deg", FLAT_RESOLUTION_DEG),
        )
        return config, None, None

    # ---- settings persistence (separate file) -------------------------------
    def _write_current_settings(self) -> None:
        try:
            _save_simple_settings(self._read_config())
        except Exception as exc:
            self._append_log(f"Could not save settings: {exc}")

    def _set_config_vars_unchecked(self, config: ProcessorConfig) -> None:
        super()._set_config_vars_unchecked(config)
        is_native = h.normalized_map_view(config.map_view) == "native"
        style = "disk" if is_native else ("zoom" if config.zoom_earth_style else "flat")
        if hasattr(self, "_map_style_var"):
            self._map_style_var.set(style)
        if hasattr(self, "output_quality_var"):
            self.output_quality_var.set(
                _valid_simple_quality(config.output_quality, config.flat_resolution_deg)
            )
        if hasattr(self, "_refresh_map_style_state"):
            self._refresh_map_style_state()

    # ---- config read: force the locked defaults -----------------------------
    def _read_config(self) -> ProcessorConfig:
        try:
            flat_min_lat = float(self.flat_min_lat_var.get())
            flat_max_lat = float(self.flat_max_lat_var.get())
            flat_min_lon = float(self.flat_min_lon_var.get())
            flat_max_lon = float(self.flat_max_lon_var.get())
        except Exception:
            flat_min_lat, flat_max_lat = FLAT_MIN_LAT, FLAT_MAX_LAT
            flat_min_lon, flat_max_lon = FLAT_MIN_LON, FLAT_MAX_LON
        try:
            map_label_size = int(self.map_label_size_var.get())
        except Exception:
            map_label_size = MAP_LABEL_SIZE
        try:
            border_line_width = float(self.border_width_var.get())
        except Exception:
            border_line_width = 1.0
        try:
            hours_back = int(self.hours_var.get())
        except Exception:
            hours_back = h.HOURS_BACK
        try:
            interval_minutes = int(self.interval_var.get())
        except Exception:
            interval_minutes = h.INTERVAL_MINUTES
        try:
            fps = int(self.fps_var.get())
        except Exception:
            fps = h.FPS
        try:
            max_flat_pixels = int(self.max_flat_pixels_var.get())
        except Exception:
            max_flat_pixels = 0
        try:
            flat_interp = self.flat_interpolation_var.get() or "bilinear"
        except Exception:
            flat_interp = "bilinear"
        try:
            download_workers = int(self.download_workers_var.get())
        except Exception:
            download_workers = h.DOWNLOAD_WORKERS
        try:
            dask_workers = int(self.dask_workers_var.get())
        except Exception:
            dask_workers = h.DASK_NUM_WORKERS
        try:
            ram_limit = float(self.ram_limit_var.get())
        except Exception:
            ram_limit = h.RAM_LIMIT_GB
        try:
            max_png = int(self.max_safe_png_pixels_var.get())
        except Exception:
            max_png = h.MAX_SAFE_PNG_PIXELS

        # Friendly quality dropdown -> flat-map resolution (higher = higher res).
        # Preserve the user's chosen preset name in output_quality even when
        # flat_resolution_deg is coarsened to stay within the RAM pixel budget.
        raw_quality = self.output_quality_var.get()
        chosen_quality = _valid_simple_quality(raw_quality, FLAT_RESOLUTION_DEG)
        flat_resolution_deg = h.output_quality_resolution_deg(chosen_quality)
        if flat_resolution_deg is None:
            flat_resolution_deg = FLAT_RESOLUTION_DEG
        else:
            try:
                provisional = ProcessorConfig(
                    ram_limit_gb=ram_limit,
                    max_flat_map_pixels=max_flat_pixels,
                )
                effective_budget = h.flat_map_pixel_budget(provisional)
                flat_resolution_deg, _adj = h.flat_resolution_for_budget(
                    flat_min_lat,
                    flat_max_lat,
                    flat_min_lon,
                    flat_max_lon,
                    flat_resolution_deg,
                    max_pixels=effective_budget,
                )
            except Exception:
                pass

        # Map style chooser:
        # - "disk" -> native round full-disk (map_view="native", zoom_earth_style=False)
        # - "flat" -> standard flat map (map_view="flat", zoom_earth_style=False)
        # - "zoom" -> Zoom Earth-style flat map (map_view="flat", zoom_earth_style=True)
        map_style = self._map_style_var.get()
        map_view = "native" if map_style == "disk" else "flat"
        zoom_earth = map_style == "zoom"

        typhoon_source = self.typhoon_source_var.get().strip() or "auto"
        typhoon_color = self.typhoon_color_var.get().strip() or h.TYPHOON_TRACK_COLOR

        return ProcessorConfig(
            user_url=self.url_var.get().strip(),
            mode=self.mode_var.get(),
            composite_choice=self.composite_var.get(),
            satellite_layer_mode="standard",  # locked
            hours_back=hours_back,
            interval_minutes=interval_minutes,
            fps=fps,
            auto_download=True,  # locked on
            gpu_acceleration=self.gpu_acceleration_var.get(),
            use_night_fallback=True,  # sensible default, hidden
            night_fallback_mode="hybrid",
            download_workers=download_workers,
            timelapse_format=self.timelapse_format_var.get(),
            delete_timelapse_frames=False,
            image_format=(self.image_format_var.get() or "png").strip().lower(),
            output_template=h.OUTPUT_TEMPLATE,
            resampler="native",  # locked to the low-RAM default
            allow_quality_fallback=False,
            add_border_lines=self.border_lines_var.get(),
            border_line_color=self.border_color_var.get(),
            border_line_width=border_line_width,
            add_map_labels=self.map_labels_var.get(),
            map_label_size=map_label_size,
            add_night_boundary=False,
            add_crosshair=False,
            crosshair_type="target",
            crosshair_color=h.CROSSHAIR_COLOR,
            zoom_earth_style=zoom_earth,
            map_view=map_view,
            flat_min_lat=flat_min_lat,
            flat_max_lat=flat_max_lat,
            flat_min_lon=flat_min_lon,
            flat_max_lon=flat_max_lon,
            flat_resolution_deg=flat_resolution_deg,
            output_quality=chosen_quality,
            ram_limit_gb=ram_limit,
            dask_chunk_size=self.chunk_var.get(),
            dask_num_workers=dask_workers,
            max_safe_png_pixels=max_png,
            max_flat_map_pixels=max_flat_pixels,
            flat_map_interpolation=flat_interp,
            segment_aware_downloads=True,
            write_metadata_sidecar=False,  # locked off
            overlay_theme="Custom (keep my colors)",
            map_label_color=self.map_label_color_var.get(),
            night_boundary_color=h.NIGHT_BOUNDARY_COLOR,
            add_typhoon_tracks=self.typhoon_tracks_var.get(),
            typhoon_track_color=typhoon_color,
            typhoon_data_source=typhoon_source,
            add_timestamp_hud=self.timestamp_hud_var.get(),
            ir_colormap=self.ir_colormap_var.get() or h.IR_COLORMAP,
            add_ir_colorbar=self.ir_colorbar_var.get(),
        )

    # ---- build the simplified UI --------------------------------------------
    def _build_ui(self) -> None:
        self._reset_root_for_rebuild()
        if not hasattr(self, "_ui_theme"):
            self._ui_theme = h.load_ui_theme_preference()
        h.apply_modern_theme(self.root, self._ui_theme)
        self.root.title(f"{APP_DISPLAY_NAME} (Simple) v{APP_VERSION}")
        h.fit_window_geometry(self.root, 1080, 840, 600, 480)
        self.root.bind("<F1>", lambda _e: self._open_help_window())

        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)

        # Ensure Simple GUI's extra vars exist and hold valid presets before building widgets.
        initial_style = (
            "disk"
            if getattr(self, "_initial_native", False)
            else ("zoom" if getattr(self, "_initial_zoom", False) else "flat")
        )
        if not hasattr(self, "_map_style_var") or not isinstance(self._map_style_var, tk.StringVar):
            self._map_style_var = tk.StringVar(value=initial_style)
        elif self._map_style_var.get() not in {"disk", "flat", "zoom"}:
            self._map_style_var.set(initial_style)

        initial_quality = getattr(
            self,
            "_initial_quality",
            _valid_simple_quality("", FLAT_RESOLUTION_DEG),
        )
        if not hasattr(self, "output_quality_var") or not isinstance(self.output_quality_var, tk.StringVar):
            self.output_quality_var = tk.StringVar(value=initial_quality)
        else:
            current_q = self.output_quality_var.get()
            if current_q not in SIMPLE_QUALITY_NAMES:
                self.output_quality_var.set(initial_quality)

        if not hasattr(self, "max_flat_pixels_var") or not isinstance(self.max_flat_pixels_var, tk.StringVar):
            self.max_flat_pixels_var = tk.StringVar(value=str(getattr(self, "_flat_pixels_default", "0")))
        if not hasattr(self, "flat_interpolation_var") or not isinstance(self.flat_interpolation_var, tk.StringVar):
            self.flat_interpolation_var = tk.StringVar(
                value=str(getattr(self, "_flat_interp_default", "bilinear"))
            )

        # -- Top Header Banner ----------------------------------------------
        header = ttk.Frame(self.root, style="Header.TFrame", padding=(18, 12))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Frame(self.root, style="HeaderAccent.TFrame", height=2).grid(row=1, column=0, sticky="ew")

        brand_box = ttk.Frame(header, style="Header.TFrame")
        brand_box.grid(row=0, column=0, sticky="w")
        ttk.Label(
            brand_box,
            text=f"🛰  {APP_DISPLAY_NAME} — Simple Edition",
            style="Header.TLabel",
        ).pack(anchor="w")
        ttk.Label(
            brand_box,
            text=f"v{APP_VERSION}  •  Streamlined Satellite Image & Timelapse Maker",
            style="HeaderSub.TLabel",
        ).pack(anchor="w", pady=(1, 0))

        header_tools = ttk.Frame(header, style="Header.TFrame")
        header_tools.grid(row=0, column=1, sticky="e")
        self._eta_pill = tk.Label(
            header_tools,
            text="\u23f1 Est. —",
            font=(h.UI_FONT_FAMILY, 9, "bold"),
            padx=10,
            pady=3,
            background=h.UI_COLORS["header_btn_bg"],
            foreground=h.UI_COLORS["header_fg"],
            relief="flat",
        )
        self._eta_pill.grid(row=0, column=0, padx=(0, 8))
        self._readiness_pill = tk.Label(
            header_tools,
            text="● Ready",
            font=(h.UI_FONT_FAMILY, 9, "bold"),
            padx=10,
            pady=3,
            background=h.UI_COLORS["success_soft"],
            foreground=h.UI_COLORS["success_fg"],
            relief="flat",
        )
        self._readiness_pill.grid(row=0, column=1, padx=(0, 10))
        self.theme_toggle_button = ttk.Button(
            header_tools,
            text="☀ Light" if self._ui_theme == "dark" else "🌙 Dark",
            style="Header.TButton",
            command=self._toggle_ui_theme,
        )
        self.theme_toggle_button.grid(row=0, column=2, padx=(0, 8))
        self.update_app_button = ttk.Button(
            header_tools, text="Update App", style="Header.TButton", command=self._update_from_github
        )
        self.update_app_button.grid(row=0, column=3, padx=(0, 6))
        self.help_button = ttk.Button(
            header_tools, text="Help (?)", style="Header.TButton", command=self._open_help_window
        )
        self.help_button.grid(row=0, column=4)
        self._bind_responsive_header(header, brand_box, header_tools, breakpoint=860)

        # -- Main Split Workspace (Scrollable Tabs + Activity Log) ----------
        self.main_pane = ttk.PanedWindow(self.root, orient="vertical")
        self.main_pane.grid(row=2, column=0, sticky="nsew", padx=14, pady=(10, 6))

        notebook_pane = ttk.Frame(self.main_pane)
        notebook_pane.columnconfigure(0, weight=1)
        notebook_pane.rowconfigure(0, weight=1)
        self.main_pane.add(notebook_pane, weight=3)

        self.notebook = ttk.Notebook(notebook_pane)
        self.notebook.grid(row=0, column=0, sticky="nsew")

        setup_tab = self._create_scrollable_tab(self.notebook, "Run Setup")
        advanced_tab = self._create_scrollable_tab(self.notebook, "Advanced")
        for col in (0, 1):
            setup_tab.columnconfigure(col, weight=1, uniform="simple_setup_cols")
        advanced_tab.columnconfigure(0, weight=1)

        self._build_setup_tab(setup_tab)
        self._build_advanced_tab(advanced_tab)
        self._build_status_and_log()
        self._build_bottom_buttons()

        self._install_tooltips()
        self._refresh_mode_state()
        self._refresh_temp_cache_summary()
        self._configure_main_split()

    # ---- Run Setup tab ------------------------------------------------------
    def _build_setup_tab(self, parent: ttk.Frame) -> None:
        # Card 1: Satellite Scan Source
        source_card, source_frame = self._create_card(parent, "1. Satellite Scan Source", "NOAA AWS S3 or Local HSD")
        source_card.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        source_frame.columnconfigure(0, weight=1)

        ttk.Label(
            source_frame,
            text="Himawari scan URL (NOAA AWS) or imported local HSD files",
            style="Field.TLabel",
        ).grid(row=0, column=0, columnspan=4, sticky="w")
        self.url_entry = ttk.Entry(source_frame, textvariable=self.url_var)
        self.url_entry.grid(row=1, column=0, sticky="ew", pady=(3, 0))

        self.latest_url_button = ttk.Button(
            source_frame, text="Latest FLDK", command=self._fill_latest_fldk_url
        )
        self.latest_url_button.grid(row=1, column=1, sticky="ew", padx=(8, 0), pady=(3, 0))
        self.scan_browser_button = ttk.Button(
            source_frame, text="Choose Scan", command=self._open_scan_browser
        )
        self.scan_browser_button.grid(row=1, column=2, sticky="ew", padx=(6, 0), pady=(3, 0))
        self.local_files_button = ttk.Button(
            source_frame, text="Local Files...", command=self._choose_local_hsd_files
        )
        self.local_files_button.grid(row=1, column=3, sticky="ew", padx=(6, 0), pady=(3, 0))

        self.local_drop_label = ttk.Label(
            source_frame,
            text="Use Local Files... to import .DAT / .DAT.bz2 segment files.",
            style="Muted.TLabel",
        )
        self.local_drop_label.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        self._setup_optional_local_drop_target()

        # Card 2 (Left): Product
        product_card, product_frame = self._create_card(parent, "2. Satellite Product")
        product_card.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 10))
        product_frame.columnconfigure(0, weight=1)

        ttk.Label(product_frame, text="Composite / Band", style="Field.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        self.product_combo = ttk.Combobox(
            product_frame,
            textvariable=self.composite_var,
            values=tuple(sorted(COMPOSITE_BANDS)),
            state="readonly",
        )
        self.product_combo.grid(row=1, column=0, sticky="ew", pady=(3, 8))

        fmt_row = ttk.Frame(product_frame)
        fmt_row.grid(row=2, column=0, sticky="ew", pady=(0, 8))
        fmt_row.columnconfigure(1, weight=1)
        fmt_row.columnconfigure(3, weight=1)
        ttk.Label(fmt_row, text="Format:", style="Field.TLabel").grid(row=0, column=0, sticky="w", padx=(0, 6))
        ttk.Combobox(
            fmt_row,
            textvariable=self.image_format_var,
            values=h.SUPPORTED_RASTER_FORMATS,
            state="readonly",
            width=8,
        ).grid(row=0, column=1, sticky="ew", padx=(0, 10))
        ttk.Label(fmt_row, text="IR Palette:", style="Field.TLabel").grid(row=0, column=2, sticky="w", padx=(0, 6))
        ttk.Combobox(
            fmt_row,
            textvariable=self.ir_colormap_var,
            values=h.IR_COLORMAPS,
            state="readonly",
            width=12,
        ).grid(row=0, column=3, sticky="ew")

        ttk.Label(product_frame, text="Run Summary", style="Field.TLabel").grid(row=3, column=0, sticky="w")
        summary_lbl = ttk.Label(
            product_frame,
            textvariable=self.run_summary_var,
            style="Muted.TLabel",
            wraplength=440,
            justify="left",
        )
        summary_lbl.grid(row=4, column=0, sticky="ew", pady=(2, 0))
        self._bind_dynamic_wraplength(summary_lbl, product_frame, margin=34)

        # Card 3 (Right): Output Mode & Timelapse Timing
        mode_card, mode_frame = self._create_card(parent, "3. Output Mode & Timelapse")
        mode_card.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 10))
        for col in (0, 1, 2, 3):
            mode_frame.columnconfigure(col, weight=1)

        mode_radios = ttk.Frame(mode_frame)
        mode_radios.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        ttk.Label(mode_radios, text="Mode:", style="Field.TLabel").pack(side="left", padx=(0, 10))
        ttk.Radiobutton(
            mode_radios,
            text="Single Image",
            variable=self.mode_var,
            value="Single Image",
            command=self._refresh_mode_state,
        ).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(
            mode_radios,
            text="Timelapse",
            variable=self.mode_var,
            value="Timelapse",
            command=self._refresh_mode_state,
        ).pack(side="left")

        ttk.Label(mode_frame, text="Hours Back", style="Field.TLabel").grid(row=1, column=0, sticky="w")
        self.hours_spin = ttk.Spinbox(mode_frame, from_=1, to=72, textvariable=self.hours_var, width=7)
        self.hours_spin.grid(row=2, column=0, sticky="ew", padx=(0, 6), pady=(2, 4))

        ttk.Label(mode_frame, text="Interval (min)", style="Field.TLabel").grid(row=1, column=1, sticky="w")
        self.interval_spin = ttk.Spinbox(mode_frame, from_=1, to=180, textvariable=self.interval_var, width=7)
        self.interval_spin.grid(row=2, column=1, sticky="ew", padx=(0, 6), pady=(2, 4))

        ttk.Label(mode_frame, text="FPS", style="Field.TLabel").grid(row=1, column=2, sticky="w")
        self.fps_spin = ttk.Spinbox(mode_frame, from_=1, to=30, textvariable=self.fps_var, width=7)
        self.fps_spin.grid(row=2, column=2, sticky="ew", padx=(0, 6), pady=(2, 4))

        ttk.Label(mode_frame, text="Animation", style="Field.TLabel").grid(row=1, column=3, sticky="w")
        self.timelapse_format_box = ttk.Combobox(
            mode_frame,
            textvariable=self.timelapse_format_var,
            values=("gif", "mp4"),
            state="readonly",
            width=7,
        )
        self.timelapse_format_box.grid(row=2, column=3, sticky="ew", pady=(2, 4))

        # Card 4: Map Style, Overlays & Region (row=3 leaves row 2 free when Cards 2 & 3 stack)
        options_card, options_frame = self._create_card(
            parent, "4. Map Style, Overlays & Region", "Projection, Quality, Labels, Borders & Tracks"
        )
        options_card.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 10))
        self._bind_responsive_two_col(parent, product_card, mode_card, row=1, breakpoint=820, uniform="simple_setup_cols")
        options_frame.columnconfigure(0, weight=3)
        options_frame.columnconfigure(1, weight=2)
        options_frame.columnconfigure(2, weight=3)

        style_bar = ttk.Frame(options_frame)
        style_bar.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 6))
        ttk.Label(style_bar, text="Map Style:", style="Field.TLabel").pack(side="left", padx=(0, 12))
        ttk.Radiobutton(
            style_bar,
            text="Native round disk",
            variable=self._map_style_var,
            value="disk",
            command=self._refresh_map_style_state,
        ).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(
            style_bar,
            text="Standard flat map",
            variable=self._map_style_var,
            value="flat",
            command=self._refresh_map_style_state,
        ).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(
            style_bar,
            text="Zoom Earth-style flat map",
            variable=self._map_style_var,
            value="zoom",
            command=self._refresh_map_style_state,
        ).pack(side="left")

        quality_bar = ttk.Frame(options_frame)
        quality_bar.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 8))
        ttk.Label(quality_bar, text="Output Quality:", style="Field.TLabel").pack(side="left", padx=(0, 10))
        self.output_quality_combo = ttk.Combobox(
            quality_bar,
            textvariable=self.output_quality_var,
            values=list(SIMPLE_QUALITY_NAMES),
            state="readonly",
            width=30,
        )
        self.output_quality_combo.pack(side="left", padx=(0, 12))
        ttk.Label(
            quality_bar,
            text="Higher = sharper flat map (auto-fits to your RAM pixel budget).",
            style="Muted.TLabel",
        ).pack(side="left")

        ttk.Separator(options_frame, orient="horizontal").grid(
            row=2, column=0, columnspan=3, sticky="ew", pady=(0, 8)
        )
        ttk.Label(options_frame, text="Overlay Layer", style="Field.TLabel").grid(
            row=3, column=0, sticky="w", pady=(0, 4)
        )
        ttk.Label(options_frame, text="Option", style="Field.TLabel").grid(
            row=3, column=1, sticky="w", pady=(0, 4)
        )
        ttk.Label(options_frame, text="Color", style="Field.TLabel").grid(
            row=3, column=2, sticky="w", pady=(0, 4)
        )

        # Labels + live colour swatch
        ttk.Checkbutton(
            options_frame,
            text="Place & city labels",
            variable=self.map_labels_var,
            command=self._refresh_mode_state,
        ).grid(row=4, column=0, sticky="w", pady=3)
        label_opt = ttk.Frame(options_frame)
        label_opt.grid(row=4, column=1, sticky="ew", padx=(0, 10), pady=3)
        ttk.Label(label_opt, text="Size:", style="Muted.TLabel").pack(side="left", padx=(0, 14))
        self.map_label_size_spin = ttk.Spinbox(
            label_opt, from_=6, to=96, textvariable=self.map_label_size_var, width=6
        )
        self.map_label_size_spin.pack(side="left")
        label_color_row, self._label_color_entry, self._label_color_btn = self._make_color_picker_row(
            options_frame,
            self.map_label_color_var,
            "Choose label colour",
            MAP_LABEL_COLOR,
            choose_cmd=self._choose_label_color,
        )
        label_color_row.grid(row=4, column=2, sticky="ew", pady=3)

        # Coastline & borders + live colour swatch
        ttk.Checkbutton(
            options_frame,
            text="Coastline & country borders",
            variable=self.border_lines_var,
            command=self._refresh_mode_state,
        ).grid(row=5, column=0, sticky="w", pady=3)
        border_opt = ttk.Frame(options_frame)
        border_opt.grid(row=5, column=1, sticky="ew", padx=(0, 10), pady=3)
        ttk.Label(border_opt, text="Width:", style="Muted.TLabel").pack(side="left", padx=(0, 6))
        self.border_width_spin = ttk.Spinbox(
            border_opt,
            from_=0.25,
            to=5.0,
            increment=0.25,
            textvariable=self.border_width_var,
            width=6,
        )
        self.border_width_spin.pack(side="left")
        border_color_row, self._border_color_entry, self._border_color_btn = self._make_color_picker_row(
            options_frame,
            self.border_color_var,
            "Choose border line color",
            h.SATELLITE_LAYER_BORDER_COLOR,
            choose_cmd=self._choose_border_color,
        )
        border_color_row.grid(row=5, column=2, sticky="ew", pady=3)

        # Typhoon / cyclone tracks + live colour swatch
        ttk.Checkbutton(
            options_frame,
            text="Typhoon / cyclone tracks",
            variable=self.typhoon_tracks_var,
            command=self._refresh_mode_state,
        ).grid(row=6, column=0, sticky="w", pady=3)
        ttk.Label(
            options_frame,
            text="Active & historical storm tracks",
            style="Muted.TLabel",
        ).grid(row=6, column=1, sticky="w", padx=(0, 10), pady=3)
        typhoon_color_row, self._typhoon_color_entry, self._typhoon_color_btn = self._make_color_picker_row(
            options_frame,
            self.typhoon_color_var,
            "Choose typhoon track color",
            h.TYPHOON_TRACK_COLOR,
        )
        typhoon_color_row.grid(row=6, column=2, sticky="ew", pady=3)

        # Timestamp HUD + IR Colorbar + Center on Storm
        ttk.Checkbutton(
            options_frame,
            text="Timestamp & satellite HUD badge",
            variable=self.timestamp_hud_var,
        ).grid(row=7, column=0, sticky="w", pady=3)
        ttk.Checkbutton(
            options_frame,
            text="IR temperature colorbar",
            variable=self.ir_colorbar_var,
        ).grid(row=7, column=1, sticky="w", padx=(0, 10), pady=3)
        self.center_typhoon_button = ttk.Button(
            options_frame,
            text="Center on Active Storm",
            style="Small.TButton",
            command=self._center_on_active_typhoon,
        )
        self.center_typhoon_button.grid(row=7, column=2, sticky="ew", pady=3)

        ttk.Separator(options_frame, orient="horizontal").grid(
            row=8, column=0, columnspan=3, sticky="ew", pady=(8, 8)
        )

        # Flat-map region bounds (responsive grid so entries scale smoothly)
        region_bar = ttk.Frame(options_frame)
        region_bar.grid(row=9, column=0, columnspan=3, sticky="ew")
        for col in (2, 4, 6, 8):
            region_bar.columnconfigure(col, weight=1)
        ttk.Label(region_bar, text="Flat-Map Region:", style="Field.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 8)
        )
        ttk.Label(region_bar, text="Min Lat:", style="Muted.TLabel").grid(row=0, column=1, padx=(0, 4))
        self.flat_min_lat_entry = ttk.Entry(region_bar, textvariable=self.flat_min_lat_var, width=6)
        self.flat_min_lat_entry.grid(row=0, column=2, sticky="ew", padx=(0, 8))
        ttk.Label(region_bar, text="Max Lat:", style="Muted.TLabel").grid(row=0, column=3, padx=(0, 4))
        self.flat_max_lat_entry = ttk.Entry(region_bar, textvariable=self.flat_max_lat_var, width=6)
        self.flat_max_lat_entry.grid(row=0, column=4, sticky="ew", padx=(0, 8))
        ttk.Label(region_bar, text="Min Lon:", style="Muted.TLabel").grid(row=0, column=5, padx=(0, 4))
        self.flat_min_lon_entry = ttk.Entry(region_bar, textvariable=self.flat_min_lon_var, width=6)
        self.flat_min_lon_entry.grid(row=0, column=6, sticky="ew", padx=(0, 8))
        ttk.Label(region_bar, text="Max Lon:", style="Muted.TLabel").grid(row=0, column=7, padx=(0, 4))
        self.flat_max_lon_entry = ttk.Entry(region_bar, textvariable=self.flat_max_lon_var, width=6)
        self.flat_max_lon_entry.grid(row=0, column=8, sticky="ew", padx=(0, 10))
        self.region_pick_button = ttk.Button(
            region_bar, text="Interactive Map...", command=self._open_region_picker
        )
        self.region_pick_button.grid(row=0, column=9, sticky="e")

        # Card 5: Readiness & Setup Status
        status_card, status_frame = self._create_card(parent, "5. Readiness & Setup Status")
        status_card.grid(row=4, column=0, columnspan=2, sticky="ew")
        status_frame.columnconfigure(0, weight=1)
        setup_lbl = ttk.Label(
            status_frame,
            textvariable=self.setup_status_var,
            style="Status.TLabel",
            wraplength=920,
            justify="left",
        )
        setup_lbl.grid(row=0, column=0, sticky="ew")
        self._bind_dynamic_wraplength(setup_lbl, status_frame, margin=34)

        for card_body in (source_frame, product_frame, mode_frame, options_frame, status_frame):
            self._apply_card_styles(card_body)

    # ---- map style state refresh --------------------------------------------
    def _refresh_map_style_state(self) -> None:
        """Enable/disable flat-map-only controls based on Map style radio & run state."""
        if not hasattr(self, "_map_style_var"):
            return
        style = self._map_style_var.get()
        is_disk = style == "disk"
        running = bool(getattr(self, "is_running", False))
        disabled = is_disk or running

        # Keep inherited map_view_var / zoom_earth_style_var aligned so
        # RegionPickerDialog, performance recommendations, and setup watchers stay synced.
        target_view = "native" if is_disk else "flat"
        target_zoom = style == "zoom"
        if hasattr(self, "map_view_var") and self.map_view_var.get() != target_view:
            self.map_view_var.set(target_view)
        if hasattr(self, "zoom_earth_style_var") and self.zoom_earth_style_var.get() != target_zoom:
            self.zoom_earth_style_var.set(target_zoom)

        entry_state = "disabled" if disabled else "normal"
        combo_state = "disabled" if disabled else "readonly"
        for attr in (
            "flat_min_lat_entry",
            "flat_max_lat_entry",
            "flat_min_lon_entry",
            "flat_max_lon_entry",
            "region_pick_button",
            "pick_region_button",
        ):
            widget = getattr(self, attr, None)
            if widget is not None:
                widget.configure(state=entry_state)
        quality_combo = getattr(self, "output_quality_combo", None)
        if quality_combo is not None:
            quality_combo.configure(state=combo_state)

        self._schedule_setup_status_update()

    # ---- Advanced tab: performance & memory limits --------------------------
    def _build_advanced_tab(self, parent: ttk.Frame) -> None:
        perf_card, perf = self._create_card(parent, "Performance & Memory Limits")
        perf_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for col in (0, 1, 2, 3):
            perf.columnconfigure(col, weight=1)

        ttk.Label(perf, text="Download Workers", style="Field.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Spinbox(perf, from_=1, to=4, textvariable=self.download_workers_var, width=8).grid(
            row=1, column=0, sticky="ew", padx=(0, 8), pady=(2, 10)
        )
        ttk.Label(perf, text="Dask Workers", style="Field.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Spinbox(perf, from_=1, to=2, textvariable=self.dask_workers_var, width=8).grid(
            row=1, column=1, sticky="ew", padx=(0, 8), pady=(2, 10)
        )
        ttk.Label(perf, text="Dask Chunk Size", style="Field.TLabel").grid(row=0, column=2, sticky="w")
        ttk.Combobox(
            perf, textvariable=self.chunk_var, values=DASK_CHUNK_CHOICES, state="readonly", width=10
        ).grid(row=1, column=2, sticky="ew", padx=(0, 8), pady=(2, 10))
        ttk.Label(perf, text="RAM Limit (GiB)", style="Field.TLabel").grid(row=0, column=3, sticky="w")
        ttk.Spinbox(
            perf, from_=1, to=64, increment=0.5, textvariable=self.ram_limit_var, width=8
        ).grid(row=1, column=3, sticky="ew", pady=(2, 10))

        ttk.Label(perf, text="Max Safe PNG Pixels", style="Field.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Spinbox(
            perf,
            from_=1_000_000,
            to=200_000_000,
            increment=1_000_000,
            textvariable=self.max_safe_png_pixels_var,
            width=12,
        ).grid(row=3, column=0, sticky="ew", padx=(0, 8), pady=(2, 10))

        ttk.Label(perf, text="Max Flat Pixels (0 = auto)", style="Field.TLabel").grid(
            row=2, column=1, columnspan=2, sticky="w"
        )
        ttk.Spinbox(
            perf,
            from_=0,
            to=h.FLAT_MAP_BUDGET_MAX,
            increment=5_000_000,
            textvariable=self.max_flat_pixels_var,
            width=14,
        ).grid(row=3, column=1, columnspan=2, sticky="ew", padx=(0, 8), pady=(2, 10))

        ttk.Label(perf, text="Flat Interpolation", style="Field.TLabel").grid(row=2, column=3, sticky="w")
        ttk.Combobox(
            perf,
            textvariable=self.flat_interpolation_var,
            values=("bilinear", "nearest"),
            state="readonly",
            width=10,
        ).grid(row=3, column=3, sticky="ew", pady=(2, 10))

        ttk.Separator(perf, orient="horizontal").grid(row=4, column=0, columnspan=4, sticky="ew", pady=(2, 8))

        presets_bar = ttk.Frame(perf)
        presets_bar.grid(row=5, column=0, columnspan=4, sticky="ew")
        ttk.Label(presets_bar, text="Hardware Auto-Tune:", style="Field.TLabel").pack(
            side="left", padx=(0, 10)
        )
        self.safe_perf_button = ttk.Button(
            presets_bar,
            text="Safe Mode",
            command=lambda: self._apply_performance_recommendation("safe"),
        )
        self.safe_perf_button.pack(side="left", padx=(0, 6))
        self.performance_reset_button = ttk.Button(
            presets_bar,
            text="Balanced (Recommended)",
            command=lambda: self._apply_performance_recommendation("balanced"),
        )
        self.performance_reset_button.pack(side="left", padx=(0, 6))
        self.best_perf_button = ttk.Button(
            presets_bar,
            text="Best Performance",
            command=lambda: self._apply_performance_recommendation("best_performance"),
        )
        self.best_perf_button.pack(side="left")

        if hasattr(self, "performance_status_var"):
            self.performance_status_label = ttk.Label(
                perf,
                textvariable=self.performance_status_var,
                style="Muted.TLabel",
                wraplength=880,
                justify="left",
            )
            self.performance_status_label.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(6, 4))
            self._bind_dynamic_wraplength(self.performance_status_label, perf, margin=34)

        ttk.Separator(perf, orient="horizontal").grid(row=7, column=0, columnspan=4, sticky="ew", pady=(4, 8))

        gpu_bar = ttk.Frame(perf)
        gpu_bar.grid(row=8, column=0, columnspan=4, sticky="ew")
        self.gpu_check = ttk.Checkbutton(
            gpu_bar,
            text="Use GPU (Experimental CuPy)",
            variable=self.gpu_acceleration_var,
            command=self._toggle_gpu_acceleration,
        )
        self.gpu_check.pack(side="left", padx=(0, 12))
        self.gpu_fix_button = ttk.Button(
            gpu_bar,
            text="GPU Fix",
            style="Small.TButton",
            command=self._open_gpu_environment_fix,
        )
        self.gpu_fix_button.pack(side="left")

        ttk.Separator(perf, orient="horizontal").grid(row=9, column=0, columnspan=4, sticky="ew", pady=(8, 8))
        cache_bar = ttk.Frame(perf)
        cache_bar.grid(row=10, column=0, columnspan=4, sticky="ew")
        cache_bar.columnconfigure(0, weight=1)
        ttk.Label(
            cache_bar,
            textvariable=self.temp_cache_summary_var,
            style="Muted.TLabel",
        ).grid(row=0, column=0, sticky="w")
        self.clear_cache_button = ttk.Button(
            cache_bar,
            text="Clear Temp Cache",
            style="Small.TButton",
            command=self._clear_temp_cache_action,
        )
        self.clear_cache_button.grid(row=0, column=1, sticky="e", padx=(8, 0))

        note_card_outer, note_card = self._create_card(parent, "Simple Edition Defaults")
        note_card_outer.grid(row=1, column=0, sticky="ew")
        note_card.columnconfigure(0, weight=1)
        note = ttk.Label(
            note_card,
            text=(
                "Simple Edition keeps satellite layer on 'standard', auto-downloads missing segments, "
                "enables hybrid night fallback for day-only products, and skips metadata sidecar files. "
                "Output and cache folders use safe defaults. Launch the Full GUI for custom templates, "
                "folder overrides, GeoTIFF output, recent-run history, and saved presets."
            ),
            style="Muted.TLabel",
            wraplength=920,
            justify="left",
        )
        note.grid(row=0, column=0, sticky="ew")
        self._bind_dynamic_wraplength(note, note_card, margin=34)
        self._apply_card_styles(perf)
        self._apply_card_styles(note_card)

    # ---- status + log + bottom buttons --------------------------------------
    def _build_status_and_log(self) -> None:
        self.log_frame = ttk.Frame(self.main_pane, padding=(0, 6, 0, 0))
        self.log_frame.columnconfigure(0, weight=1)
        self.log_frame.rowconfigure(1, weight=1)
        self.main_pane.add(self.log_frame, weight=1)

        status_strip = ttk.Frame(self.log_frame)
        status_strip.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        status_strip.columnconfigure(1, weight=1)
        ttk.Label(status_strip, text="Activity Log", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w", padx=(0, 12)
        )
        self.progress_bar = ttk.Progressbar(status_strip, variable=self.progress_var, maximum=100)
        self.progress_bar.grid(row=0, column=1, sticky="ew")
        ttk.Label(status_strip, textvariable=self.status_var, style="StatusStrong.TLabel").grid(
            row=0, column=2, sticky="e", padx=(12, 0)
        )
        ttk.Label(status_strip, textvariable=self.phase_var, style="Phase.TLabel").grid(
            row=0, column=3, sticky="e", padx=(10, 8)
        )
        ttk.Button(
            status_strip, text="Clear", style="Small.TButton", command=self._clear_log_widget
        ).grid(row=0, column=4, sticky="e")

        self.log_text = tk.Text(self.log_frame, height=9, state="disabled", wrap="word")
        h.style_text_widget(self.log_text, "log")
        self.log_text.grid(row=1, column=0, sticky="nsew")
        log_scroll = ttk.Scrollbar(self.log_frame, orient="vertical", command=self.log_text.yview)
        log_scroll.grid(row=1, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=log_scroll.set)
        self._flush_pending_log_messages()

    def _build_bottom_buttons(self) -> None:
        buttons = ttk.Frame(self.root, padding=(14, 4, 14, 12))
        buttons.grid(row=3, column=0, sticky="ew")
        buttons.columnconfigure(0, weight=1)

        primary_bar = h._ResponsiveButtonBar(buttons, hgap=6, vgap=5)
        primary_bar.grid(row=0, column=0, sticky="ew")

        self.start_button = primary_bar.add(
            ttk.Button(primary_bar, text="▶  Start Processing", command=self._start, style="Primary.TButton")
        )
        self.stop_button = primary_bar.add(
            ttk.Button(
                primary_bar,
                text="■  Stop",
                command=self._stop_current_task,
                style="Danger.TButton",
                state="disabled",
            )
        )
        self.preview_button = primary_bar.add(
            ttk.Button(primary_bar, text="Quick Look", command=self._start_preview)
        )
        self.true_color_set_button = primary_bar.add(
            ttk.Button(primary_bar, text="3 TC Styles", command=self._start_true_color_set)
        )
        self.pick_region_button = primary_bar.add(
            ttk.Button(primary_bar, text="Pick Region", command=self._open_region_picker)
        )
        self.compare_button = primary_bar.add(
            ttk.Button(primary_bar, text="Compare", command=self._open_style_compare)
        )
        self.open_output_button = primary_bar.add(
            ttk.Button(primary_bar, text="Open Outputs", command=self._open_output_folder)
        )
        self.open_last_button = primary_bar.add(
            ttk.Button(primary_bar, text="Open Last", command=self._open_last_output)
        )
        primary_bar.add(ttk.Button(primary_bar, text="Close", command=self._terminate_app))
        primary_bar.reflow(1000)

        secondary_bar = h._ResponsiveButtonBar(buttons, hgap=5, vgap=4)
        secondary_bar.grid(row=1, column=0, sticky="ew", pady=(6, 0))

        self.check_env_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Check Env", style="Small.TButton", command=self._open_environment_check)
        )
        self.quick_fix_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Quick Fix", style="Small.TButton", command=self._open_environment_fix)
        )
        self.auto_fix_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Auto Fix", style="Small.TButton", command=self._open_environment_auto_fix)
        )
        self.test_host_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Test Data Host", style="Small.TButton", command=self._start_connectivity_check)
        )
        self.copy_paths_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Copy Paths", style="Small.TButton", command=self._copy_output_paths)
        )
        self.copy_log_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Copy Log", style="Small.TButton", command=self._copy_current_log)
        )
        self.copy_error_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Copy Error", style="Small.TButton", command=self._copy_error_report)
        )
        self.copy_settings_button = secondary_bar.add(
            ttk.Button(secondary_bar, text="Copy Settings", style="Small.TButton", command=self._copy_last_settings)
        )
        secondary_bar.reflow(1000)

    # ---- colour choosers (save on pick, like the full GUI) ------------------
    def _choose_label_color(self) -> None:
        self._choose_color(self.map_label_color_var, "Choose label colour", MAP_LABEL_COLOR)

    # ---- refresh mode state: keep start/stop, timelapse & map controls synced
    def _refresh_mode_state(self) -> None:
        super()._refresh_mode_state()
        running = bool(getattr(self, "is_running", False))
        start_btn = getattr(self, "start_button", None)
        stop_btn = getattr(self, "stop_button", None)
        if start_btn is not None:
            start_btn.configure(state="disabled" if running else "normal")
        if stop_btn is not None:
            stop_btn.configure(state="normal" if running else "disabled")
        self._refresh_map_style_state()


def launch_simple_gui() -> None:
    h.enable_windows_dpi_awareness()
    try:
        from tkinterdnd2 import TkinterDnD  # type: ignore

        root = TkinterDnD.Tk()
    except Exception:
        root = tk.Tk()
    HimawariSimpleApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        print(f"Loading {APP_DISPLAY_NAME} (Simple) v{APP_VERSION}...", flush=True)
        launch_simple_gui()
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        raise SystemExit(130)
