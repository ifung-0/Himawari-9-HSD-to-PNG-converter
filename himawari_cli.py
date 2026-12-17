from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import textwrap
from dataclasses import fields
from pathlib import Path
from typing import Any

import himawari_lowram_processor as processor


PROJECT_DIR = Path(__file__).resolve().parent


_VT100_ENABLED = False


def _enable_windows_vt100() -> None:
    global _VT100_ENABLED
    if _VT100_ENABLED or sys.platform != "win32":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
        _VT100_ENABLED = True
    except Exception:  # noqa: BLE001
        pass


def _ansi_enabled() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    try:
        if not sys.stdout.isatty():
            return False
    except Exception:  # noqa: BLE001
        return False
    _enable_windows_vt100()
    return True


def _c(text: str, code: str) -> str:
    if not _ansi_enabled():
        return text
    return f"\033[{code}m{text}\033[0m"


def terminal_width(min_w: int = 44, max_w: int = 108) -> int:
    """Return live terminal width clamped to a clean readable band."""
    try:
        cols = int(shutil.get_terminal_size((80, 24)).columns)
    except Exception:  # noqa: BLE001
        cols = 80
    return max(min_w, min(max_w, max(24, cols - 2)))


def _progress_bar(current: int, total: int, width: int | None = None) -> str:
    if total <= 0:
        return ""
    if width is None:
        cols = terminal_width(min_w=40, max_w=120)
        width = max(10, min(32, cols // 4))
    ratio = max(0.0, min(1.0, float(current) / float(total)))
    filled = int(round(ratio * width))
    return "[" + ("#" * filled) + ("-" * max(0, width - filled)) + f"] {int(round(ratio * 100)):3d}%"


def format_time_estimate_line(config: processor.ProcessorConfig) -> str:
    """Return a concise pre-run time estimate breakdown for ``config``."""
    try:
        return processor.estimate_run_time(config).format_breakdown()
    except Exception:
        return "unavailable"


def yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _fmt_bool(value: bool) -> str:
    return _c("yes", "1;32") if value else _c("no", "2")


def parse_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "t", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "f", "no", "n", "off"}:
        return False
    raise argparse.ArgumentTypeError(f"Expected yes/no, true/false, or 1/0; got {value!r}")


def config_field_names() -> set[str]:
    return {field.name for field in fields(processor.ProcessorConfig)}


def set_output_dir(path: str | None) -> None:
    if path:
        processor.OUTPUT_DIR = Path(path).expanduser().resolve()


def set_temp_dir(path: str | None) -> None:
    if path:
        processor.TEMP_DIR = Path(path).expanduser().resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Command-line interface for the Himawari-8/9 low-RAM processor.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--menu", action="store_true", help="Open the interactive CLI menu.")
    parser.add_argument("--run", action="store_true", help="Run once with the provided options.")
    parser.add_argument("--estimate", action="store_true", help="Print the pre-run summary and estimated duration, then exit.")
    parser.add_argument(
        "--true-color-set",
        action="store_true",
        help=(
            "Render the True Color Reproduction product across all three map styles "
            "(native round disk, standard flat map, Zoom Earth-style flat map), "
            "then exit."
        ),
    )
    parser.add_argument("--check-env", action="store_true", help="Run check_environment.py before any processing.")
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show detailed app and CLI version information, then exit.",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help=(
            "Download the latest code from the project's main branch on GitHub, "
            "back up and replace the local program files, then exit."
        ),
    )
    parser.add_argument("--output-dir", help="Folder for final outputs.")
    parser.add_argument("--temp-dir", help="Folder for downloaded DAT files and temporary frame data.")

    parser.add_argument("--url", dest="user_url", default=None, help="NOAA AWS Himawari AHI URL.")
    parser.add_argument("--mode", metavar="MODE", default=None, help='Output mode: "Single Image" or "Timelapse".')
    parser.add_argument(
        "--composite",
        dest="composite_choice",
        metavar="NAME",
        default=None,
        help='Composite or band name, for example "True Color Reproduction Image" or "B13 (Infrared Window)".',
    )
    parser.add_argument("--hours-back", type=int, default=None)
    parser.add_argument("--interval-minutes", type=int, default=None)
    parser.add_argument("--fps", type=int, default=None)
    parser.add_argument("--download-workers", type=int, default=None)
    parser.add_argument("--dask-workers", dest="dask_num_workers", type=int, default=None)
    parser.add_argument("--chunk-size", dest="dask_chunk_size", choices=processor.DASK_CHUNK_CHOICES, default=None)
    parser.add_argument("--ram-limit-gb", type=float, default=None)
    parser.add_argument("--image-format", metavar="png|jpg|webp|tif", default=None)
    parser.add_argument("--image-quality", type=int, default=None, help="JPEG/WebP quality (50-100).")
    parser.add_argument(
        "--export-aspect",
        dest="export_aspect_preset",
        choices=processor.EXPORT_ASPECT_ORDER,
        default=None,
        help="Optional output aspect/resolution crop preset (e.g. 16:9 4K wallpaper, 1:1, 9:16).",
    )
    parser.add_argument(
        "--output-template",
        default=None,
        help="Output filename template with tokens like {scan_time}, {area}, and {product}.",
    )
    parser.add_argument("--timelapse-format", metavar="gif|mp4", default=None)
    parser.add_argument("--resampler", metavar="native|nearest", default=None)
    parser.add_argument("--night-fallback-mode", metavar="hybrid|whole_frame_ir", default=None)
    parser.add_argument("--map-view", metavar="native|flat", default=None)
    parser.add_argument("--flat-min-lat", type=float, default=None)
    parser.add_argument("--flat-max-lat", type=float, default=None)
    parser.add_argument("--flat-min-lon", type=float, default=None)
    parser.add_argument("--flat-max-lon", type=float, default=None)
    parser.add_argument("--flat-resolution-deg", type=float, default=None)
    parser.add_argument(
        "--flat-interpolation",
        dest="flat_map_interpolation",
        choices=["bilinear", "nearest"],
        default=None,
        help=(
            "Flat-map resampling: 'bilinear' (smoother, default) or 'nearest' "
            "(crisper, faster). Only affects flat maps."
        ),
    )
    parser.add_argument(
        "--max-flat-pixels",
        dest="max_flat_map_pixels",
        type=int,
        default=None,
        help=(
            "Maximum flat-map pixel budget. 0 = auto (tiered by the RAM limit: "
            "30M <4GiB, 80M <8GiB, 200M <16GiB, 400M >=16GiB)."
        ),
    )
    parser.add_argument(
        "--quality",
        dest="output_quality",
        choices=[processor.CUSTOM_QUALITY_LABEL, *[name for name, _deg in processor.OUTPUT_QUALITY_LEVELS]],
        default=None,
        help=(
            "Flat-map output quality (higher = higher resolution). Sets the "
            "degrees-per-pixel; overrides --flat-resolution-deg when both are given. "
            "Use 'Custom' together with --flat-resolution-deg for a free choice, or "
            "on its own it simply keeps the current/default resolution. "
            "Native output is always full sensor resolution."
        ),
    )



    parser.add_argument("--auto-download", type=parse_bool, default=None)
    parser.add_argument("--gpu-acceleration", type=parse_bool, default=None)
    parser.add_argument("--night-fallback", dest="use_night_fallback", type=parse_bool, default=None)
    parser.add_argument("--delete-frames", dest="delete_timelapse_frames", type=parse_bool, default=None)
    parser.add_argument("--quality-fallback", dest="allow_quality_fallback", type=parse_bool, default=None)
    parser.add_argument("--border-lines", dest="add_border_lines", type=parse_bool, default=None)
    parser.add_argument("--border-color", dest="border_line_color", default=None)
    parser.add_argument("--border-width", dest="border_line_width", type=float, default=None)
    parser.add_argument("--map-labels", dest="add_map_labels", type=parse_bool, default=None)
    parser.add_argument("--map-label-size", type=int, default=None)
    parser.add_argument("--night-boundary", dest="add_night_boundary", type=parse_bool, default=None)
    parser.add_argument("--crosshair", dest="add_crosshair", type=parse_bool, default=None)
    parser.add_argument("--crosshair-type", choices=processor.CROSSHAIR_TYPES, default=None)
    parser.add_argument("--crosshair-color", default=None)
    parser.add_argument("--zoom-earth-style", dest="zoom_earth_style", type=parse_bool, default=None)
    parser.add_argument("--typhoon-tracks", dest="add_typhoon_tracks", type=parse_bool, default=None,
                        help="Draw typhoon/tropical-cyclone tracks when track data is available.")
    parser.add_argument("--typhoon-color", dest="typhoon_track_color", default=None,
                        help="Typhoon track/label color (name, #RRGGBB, or R,G,B).")
    parser.add_argument("--typhoon-source", dest="typhoon_data_source", default=None,
                        help="Typhoon data source: 'auto', a JSON file/folder path, or an http(s) URL.")
    parser.add_argument("--follow-typhoon", type=parse_bool, default=None,
                        help="Pan flat-map crop frame-by-frame to follow an active storm during a timelapse.")
    parser.add_argument("--follow-typhoon-span", dest="follow_typhoon_span_deg", type=float, default=None,
                        help="Half-span in degrees around the storm eye (2-55).")
    parser.add_argument("--timestamp-hud", dest="add_timestamp_hud", type=parse_bool, default=None,
                        help="Burn a translucent scan timestamp + satellite HUD badge into a corner.")
    parser.add_argument("--hud-tz-offset", dest="hud_tz_offset_hours", type=float, default=None,
                        help="Optional local timezone offset in hours beside UTC (-14 to +14).")
    parser.add_argument("--hud-position", choices=processor.HUD_POSITIONS, default=None,
                        help="Corner for the timestamp HUD badge.")
    parser.add_argument("--ir-colormap", choices=processor.IR_COLORMAPS, default=None,
                        help="Apply a meteorological IR LUT (dvorak_bd, rainbow_ir, water_vapor, inferno) to IR single bands.")
    parser.add_argument("--ir-colorbar", dest="add_ir_colorbar", type=parse_bool, default=None,
                        help="Draw a -90C..+30C temperature legend when an IR colormap is active.")
    parser.add_argument("--max-cache-gb", dest="max_temp_cache_gb", type=float, default=None,
                        help="Auto-prune oldest cached segment files when temp folder exceeds this size in GiB (0 = unlimited).")

    # Convenience studio actions & batch/watch modes
    parser.add_argument("--region", default=None,
                        help='Apply a named region preset (e.g. "Australia", "Japan", "Full Disk (native)"). Use --list-regions to view all.')
    parser.add_argument("--list-regions", action="store_true",
                        help="List all built-in region presets and exit.")
    parser.add_argument("--browse-scans", action="store_true",
                        help="List recent Himawari FLDK scans on NOAA AWS and exit.")
    parser.add_argument("--center-typhoon", nargs="?", const="", default=None, metavar="NAME",
                        help="Auto-crop flat-map bounds onto the strongest active typhoon (or match NAME).")
    parser.add_argument("--cache-status", action="store_true",
                        help="Display temp segment cache size and file count, then exit.")
    parser.add_argument("--clear-cache", action="store_true",
                        help="Delete all cached files from the temp segment folder, then exit.")
    parser.add_argument("--batch-products", nargs="+", metavar="PRODUCT", default=None,
                        help="Render multiple products sequentially while sharing downloaded temp segments.")
    parser.add_argument("--batch-regions", nargs="+", metavar="REGION", default=None,
                        help="Optional list of region presets paired with --batch-products.")
    parser.add_argument("--watch", action="store_true",
                        help="Live auto-poll NOAA AWS for new 10-minute scans and render automatically.")
    parser.add_argument("--watch-interval", type=int, default=600,
                        help="Seconds between NOAA AWS polls in --watch mode (minimum 30).")
    parser.add_argument("--watch-wallpaper", action="store_true",
                        help="Update desktop wallpaper automatically on each new scan in --watch mode.")
    parser.add_argument("--watch-rolling", action="store_true",
                        help="Maintain a rolling timelapse animation across recent frames in --watch mode.")
    parser.add_argument("--watch-max-polls", type=int, default=0,
                        help="Stop --watch mode after N polls (0 = run until Ctrl+C).")
    return parser


def format_version_report() -> str:
    # The CLI is a thin front-end over the processor engine, so the single
    # source of truth for the version is processor.APP_VERSION. Reporting it
    # here (rather than a separate, drift-prone CLI constant) keeps the CLI and
    # GUI versions identical.
    return "\n".join(
        [
            processor.APP_DISPLAY_NAME,
            "-" * len(processor.APP_DISPLAY_NAME),
            f"App version: {processor.APP_VERSION}",
            "CLI:         himawari_cli.py (matches the app version above)",
            f"Engine:      himawari_lowram_processor.py",
            f"Python:      {sys.executable}",
            f"Project:     {PROJECT_DIR}",
        ]
    )


def run_self_update() -> int:
    """Update the local program files from the project's main branch on GitHub."""
    branch = getattr(processor, "GITHUB_QUICK_FIX_BRANCH", "main")
    print(f"Updating from the '{branch}' branch of github.com/{processor.GITHUB_REPO} ...")
    try:
        summary = processor.perform_self_update(PROJECT_DIR, log=print, branch=branch)
    except Exception as exc:  # noqa: BLE001 - surface any failure to the user
        print(f"Update failed: {exc}")
        return 1
    info = summary if isinstance(summary, dict) else {}
    updated = ", ".join(info.get("updated", []) or []) or "(none)"
    backup_dir = info.get("backup_dir", "")
    print()
    print("Update complete.")
    print(f"  Updated files: {updated}")
    if backup_dir:
        print(f"  Backup saved to: {backup_dir}")
    print("  Please re-run the program to use the new version.")
    return 0


def config_from_args(args: argparse.Namespace) -> processor.ProcessorConfig:
    values: dict[str, Any] = {}
    names = config_field_names()
    for name in names:
        value = getattr(args, name, None)
        if value is not None:
            values[name] = value

    region = getattr(args, "region", None)
    if region:
        if region == processor.AREA_PRESET_FULL_DISK:
            values["map_view"] = "native"
            values["zoom_earth_style"] = False
        elif region in processor.AREA_PRESETS:
            min_lat, max_lat, min_lon, max_lon = processor.AREA_PRESETS[region]
            values.setdefault("map_view", "flat")
            values["map_view"] = "flat"
            values["flat_min_lat"] = float(min_lat)
            values["flat_max_lat"] = float(max_lat)
            values["flat_min_lon"] = float(min_lon)
            values["flat_max_lon"] = float(max_lon)
        else:
            known = ", ".join([processor.AREA_PRESET_FULL_DISK, *sorted(processor.AREA_PRESETS)])
            raise argparse.ArgumentTypeError(f"Unknown region preset {region!r}. Available: {known}")
    # The friendly quality level drives the flat-map resolution (and wins over an
    # explicit --flat-resolution-deg). Higher quality == finer degrees-per-pixel.
    quality = getattr(args, "output_quality", None)
    if quality is not None and quality != processor.CUSTOM_QUALITY_LABEL:
        deg = processor.output_quality_resolution_deg(quality)
        if deg is not None:
            # Keep the chosen quality runnable for the current region: coarsen it
            # if the full flat map would exceed the safe pixel budget (the GUI does
            # the same). Only applies to flat maps and only to the friendly levels.
            if processor.normalized_map_view(values.get("map_view", processor.MAP_VIEW)) == "flat":
                # Build a provisional config so the effective (RAM-tiered or
                # explicit) pixel budget is honoured, not just the legacy floor.
                provisional = processor.ProcessorConfig(**values)
                budget = processor.flat_map_pixel_budget(provisional)
                fitted, adjusted = processor.flat_resolution_for_budget(
                    values.get("flat_min_lat", processor.FLAT_MIN_LAT),
                    values.get("flat_max_lat", processor.FLAT_MAX_LAT),
                    values.get("flat_min_lon", processor.FLAT_MIN_LON),
                    values.get("flat_max_lon", processor.FLAT_MAX_LON),
                    deg,
                    max_pixels=budget,
                )
                if adjusted:
                    print(
                        f"Output quality '{quality}' coarsened to {fitted:g} deg/px so the "
                        f"region stays under the {budget:,} px flat-map budget."
                    )
                deg = fitted
            values["flat_resolution_deg"] = deg
            values["output_quality"] = processor.output_quality_for_resolution(deg)

    if (
        "flat_resolution_deg" in values
        and "output_quality" not in values
    ):
        # A manual resolution means the quality label follows the resolution
        # (a named preset when it matches, otherwise "Custom"). This also covers
        # the "Custom" quality choice: it deliberately does NOT override the
        # resolution, so any explicit --flat-resolution-deg (or the default)
        # is kept and the label simply reflects what it resolves to.
        values["output_quality"] = processor.output_quality_for_resolution(
            values["flat_resolution_deg"]
        )

    config = processor.layer_defaults_config(processor.ProcessorConfig(**values))
    try:
        processor.validate_configuration(config)
        setup_errors = processor.setup_configuration_errors(config)
        if setup_errors:
            raise ValueError(setup_errors[0])
    except Exception as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    return config


def print_config(config: processor.ProcessorConfig) -> None:
    width = terminal_width()
    rule = "-" * width
    print()
    title = "Current settings"
    print(_c(title, "1;36"))
    print(_c(rule, "36"))
    print(_c("  Source & Product", "1;35"))
    print(f"    URL:                {config.user_url}")
    print(f"    Mode:               {_c(config.mode, '1')}")
    print(f"    Composite/Band:     {_c(config.composite_choice, '33')}")
    print(f"    Estimated time:     {_c(format_time_estimate_line(config), '1;32')}")
    print(f"    Hours back:         {config.hours_back}")
    print(f"    Interval minutes:   {config.interval_minutes}")
    print(f"    FPS:                {config.fps}")
    print(f"    Image format:       {config.image_format} (quality {config.image_quality})")
    print(f"    Export aspect:      {config.export_aspect_preset}")
    print(f"    Timelapse format:   {config.timelapse_format}")
    print(f"    Resampler:          {config.resampler}")
    print(_c("  Map & Overlays", "1;35"))
    print(f"    Map view:           {_c(config.map_view, '36')}")
    if processor.is_flat_map(config):
        print(
            "    Flat bounds:        "
            f"Web Mercator, lat {config.flat_min_lat:g}..{config.flat_max_lat:g}, "
            f"lon {config.flat_min_lon:g}..{config.flat_max_lon:g}, "
            f"{config.flat_resolution_deg:g} deg/px at equator"
        )
        print(
            f"    Output quality:     {processor.output_quality_for_resolution(config.flat_resolution_deg)}"
        )
        print(f"    Flat interpolation: {config.flat_map_interpolation}")
        budget = processor.flat_map_pixel_budget(config)
        if int(getattr(config, "max_flat_map_pixels", 0) or 0) > 0:
            print(f"    Max flat pixels:    {config.max_flat_map_pixels:,} (explicit)")
        else:
            print(
                f"    Max flat pixels:    {budget:,} (auto, RAM tier "
                f"{float(config.ram_limit_gb):g} GiB)"
            )
    print(f"    Zoom Earth style:   {_fmt_bool(config.zoom_earth_style)}")
    print(f"    Border lines:       {_fmt_bool(config.add_border_lines)}")
    print(f"    Border color/width: {config.border_line_color} / {config.border_line_width}")
    print(f"    Map labels:         {_fmt_bool(config.add_map_labels)}")
    print(f"    Map label size:     {config.map_label_size}")
    print(f"    Night boundary:     {_fmt_bool(config.add_night_boundary)}")
    print(f"    Crosshair:          {_fmt_bool(config.add_crosshair)}")
    print(f"    Crosshair style:    {config.crosshair_type} / {config.crosshair_color}")
    print(f"    Typhoon tracks:     {_fmt_bool(config.add_typhoon_tracks)}")
    print(f"    Typhoon color/src:  {config.typhoon_track_color} / {config.typhoon_data_source}")
    print(f"    Follow typhoon:     {_fmt_bool(config.follow_typhoon)} (span {config.follow_typhoon_span_deg:g} deg)")
    print(f"    IR colormap:        {config.ir_colormap} (colorbar: {yes_no(config.add_ir_colorbar)})")
    print(f"    Timestamp HUD:      {_fmt_bool(config.add_timestamp_hud)} ({config.hud_position}, UTC{config.hud_tz_offset_hours:+g})")
    print(_c("  Processing & Paths", "1;35"))
    print(f"    Auto-download:      {_fmt_bool(config.auto_download)}")
    print(f"    GPU acceleration:   {_fmt_bool(config.gpu_acceleration)}")
    print(f"    Night fallback:     {_fmt_bool(config.use_night_fallback)}")
    print(f"    Night mode:         {config.night_fallback_mode}")
    print(f"    Delete frames:      {_fmt_bool(config.delete_timelapse_frames)}")
    print(f"    Quality fallback:   {_fmt_bool(config.allow_quality_fallback)}")
    print(f"    Download workers:   {config.download_workers}")
    print(f"    Dask workers:       {config.dask_num_workers}")
    print(f"    Dask chunk size:    {config.dask_chunk_size}")
    print(f"    RAM limit GiB:      {config.ram_limit_gb}")
    print(f"    Output folder:      {processor.OUTPUT_DIR}")
    print(f"    Temp folder:        {processor.TEMP_DIR} (max cache: {config.max_temp_cache_gb:g} GiB)")
    print(_c(rule, "36"))


def prompt_text(label: str, current: str) -> str:
    value = input(f"{label} [{current}]: ").strip()
    return value or current


def prompt_choice(label: str, current: str, choices: tuple[str, ...] | list[str]) -> str:
    print(f"{label}:")
    for idx, choice in enumerate(choices, start=1):
        marker = " *" if choice == current else ""
        print(f"  {idx}. {choice}{marker}")
    raw = input(f"Choose 1-{len(choices)} or press Enter to keep [{current}]: ").strip()
    if not raw:
        return current
    try:
        index = int(raw)
    except ValueError:
        print("Invalid number; keeping current value.")
        return current
    if 1 <= index <= len(choices):
        return choices[index - 1]
    print("Choice out of range; keeping current value.")
    return current


def prompt_bool(label: str, current: bool) -> bool:
    raw = input(f"{label} [{yes_no(current)}]: ").strip()
    if not raw:
        return current
    try:
        return parse_bool(raw)
    except argparse.ArgumentTypeError as exc:
        print(f"{exc}; keeping current value.")
        return current


def prompt_int(label: str, current: int, minimum: int | None = None, maximum: int | None = None) -> int:
    raw = input(f"{label} [{current}]: ").strip()
    if not raw:
        return current
    try:
        value = int(raw)
    except ValueError:
        print("Invalid integer; keeping current value.")
        return current
    if minimum is not None and value < minimum:
        print(f"Value is below {minimum}; keeping current value.")
        return current
    if maximum is not None and value > maximum:
        print(f"Value is above {maximum}; keeping current value.")
        return current
    return value


def prompt_float(label: str, current: float, minimum: float | None = None) -> float:
    raw = input(f"{label} [{current}]: ").strip()
    if not raw:
        return current
    try:
        value = float(raw)
    except ValueError:
        print("Invalid number; keeping current value.")
        return current
    if minimum is not None and value < minimum:
        print(f"Value is below {minimum}; keeping current value.")
        return current
    return value


def edit_basic_settings(config: processor.ProcessorConfig) -> processor.ProcessorConfig:
    values = config.__dict__.copy()
    values["user_url"] = prompt_text("Himawari URL", config.user_url)
    values["mode"] = prompt_choice("Output mode", config.mode, ("Single Image", "Timelapse"))
    values["composite_choice"] = prompt_choice("Composite / band", config.composite_choice, sorted(processor.COMPOSITE_BANDS))
    values["image_format"] = prompt_choice("Image format", config.image_format, processor.SUPPORTED_RASTER_FORMATS)
    if values["mode"] == "Timelapse":
        values["hours_back"] = prompt_int("Hours back", config.hours_back, 1, 240)
        values["interval_minutes"] = prompt_int("Interval minutes", config.interval_minutes, 1, 240)
        values["fps"] = prompt_int("FPS", config.fps, 1, 60)
        values["timelapse_format"] = prompt_choice("Timelapse format", config.timelapse_format, ("gif", "mp4"))
        values["delete_timelapse_frames"] = prompt_bool("Delete frame images after assembly", config.delete_timelapse_frames)
    values["auto_download"] = prompt_bool("Auto-download missing files", config.auto_download)
    values["gpu_acceleration"] = prompt_bool("Use GPU acceleration (experimental)", config.gpu_acceleration)
    values["use_night_fallback"] = prompt_bool("Use night fallback for day-only products", config.use_night_fallback)
    values["night_fallback_mode"] = prompt_choice(
        "Night fallback mode",
        config.night_fallback_mode,
        ("hybrid", "whole_frame_ir"),
    )
    values["allow_quality_fallback"] = prompt_bool("Allow lower-quality true color fallback", config.allow_quality_fallback)
    return processor.ProcessorConfig(**values)


def edit_advanced_settings(config: processor.ProcessorConfig) -> processor.ProcessorConfig:
    values = config.__dict__.copy()
    values["download_workers"] = prompt_int("Download workers", config.download_workers, 1, 4)
    values["dask_num_workers"] = prompt_int("Dask workers", config.dask_num_workers, 1, 2)
    values["dask_chunk_size"] = prompt_choice("Dask chunk size", config.dask_chunk_size, processor.DASK_CHUNK_CHOICES)
    values["ram_limit_gb"] = prompt_float("RAM limit GiB", config.ram_limit_gb, 1.0)
    values["resampler"] = prompt_choice("Resampler", config.resampler, ("native", "nearest"))
    values["map_view"] = prompt_choice("Map view", config.map_view, ("native", "flat"))
    if processor.normalized_map_view(values["map_view"]) == "flat":
        values["flat_min_lat"] = prompt_float("Flat min latitude", config.flat_min_lat, -90.0)
        values["flat_max_lat"] = prompt_float("Flat max latitude", config.flat_max_lat, -90.0)
        values["flat_min_lon"] = prompt_float("Flat min longitude", config.flat_min_lon, -360.0)
        values["flat_max_lon"] = prompt_float("Flat max longitude", config.flat_max_lon, -360.0)
        # Friendly quality choice fills the resolution; "Custom" asks for deg/px.
        current_quality = processor.output_quality_for_resolution(config.flat_resolution_deg)
        # output_quality_names() already includes "Custom"; list it first without
        # duplicating it.
        quality_choices = (
            processor.CUSTOM_QUALITY_LABEL,
            *[n for n in processor.output_quality_names() if n != processor.CUSTOM_QUALITY_LABEL],
        )
        chosen_quality = prompt_choice(
            "Output quality (higher = higher resolution)",
            current_quality,
            quality_choices,
        )
        quality_deg = processor.output_quality_resolution_deg(chosen_quality)

        if quality_deg is None:
            values["flat_resolution_deg"] = prompt_float(
                "Flat resolution degrees/px", config.flat_resolution_deg, 0.001
            )
            values["output_quality"] = processor.output_quality_for_resolution(
                values["flat_resolution_deg"]
            )
        else:
            values["flat_resolution_deg"] = quality_deg
            values["output_quality"] = chosen_quality
    values["output_template"] = prompt_text("Output filename template", config.output_template)
    values["add_border_lines"] = prompt_bool("Draw coastline/country borders", config.add_border_lines)
    values["border_line_color"] = prompt_text("Border line color", config.border_line_color)
    values["border_line_width"] = prompt_float("Border line width", config.border_line_width, 0.25)
    values["add_map_labels"] = prompt_bool("Flat map labels", config.add_map_labels)
    values["map_label_size"] = prompt_int(
        "Flat map label size",
        config.map_label_size,
        processor.MAP_LABEL_SIZE_MIN,
        processor.MAP_LABEL_SIZE_MAX,
    )
    values["add_night_boundary"] = prompt_bool("Flat map night boundary", config.add_night_boundary)
    values["add_crosshair"] = prompt_bool("Flat map crosshair", config.add_crosshair)
    values["crosshair_type"] = prompt_choice("Crosshair type", config.crosshair_type, processor.CROSSHAIR_TYPES)
    values["crosshair_color"] = prompt_text("Crosshair color", config.crosshair_color)
    values["zoom_earth_style"] = prompt_bool("Zoom Earth-style flat map", config.zoom_earth_style)
    values["add_typhoon_tracks"] = prompt_bool("Draw typhoon tracks (when data available)", config.add_typhoon_tracks)
    if values["add_typhoon_tracks"]:
        values["typhoon_track_color"] = prompt_text("Typhoon track color", config.typhoon_track_color)
        values["typhoon_data_source"] = prompt_text(
            "Typhoon data source (auto / file / URL)", config.typhoon_data_source
        )
    output_dir = prompt_text("Output folder", str(processor.OUTPUT_DIR))
    temp_dir = prompt_text("Temp folder", str(processor.TEMP_DIR))
    # Build the config first so a validation error while constructing it never
    # leaves the global OUTPUT_DIR/TEMP_DIR half-updated (the previous order
    # mutated the globals before this could fail, so a failed edit changed the
    # output folders as a side effect).
    updated = processor.ProcessorConfig(**values)
    set_output_dir(output_dir)
    set_temp_dir(temp_dir)
    return updated


def run_environment_check() -> int:
    command = [sys.executable, str(PROJECT_DIR / "check_environment.py")]
    return subprocess.call(command, cwd=PROJECT_DIR)


def run_processor(config: processor.ProcessorConfig) -> list[Path]:
    processor.validate_configuration(config)
    est_sec: float | None = None
    try:
        est = processor.estimate_run_time(config)
        est_sec = est.total_seconds
        print(_c(f"Estimated time: {est.format_breakdown()}", "1;32"))
    except Exception:
        pass
    eta_estimator = processor.ProgressEtaEstimator()
    eta_estimator.start_run(estimated_total_seconds=est_sec)

    def progress(message: str, current: int | None, total: int | None) -> None:
        eta_text = eta_estimator.update(message, current, total)
        if not eta_text and (current is None or not total):
            eta_text = eta_estimator.format_live_eta(message, current, total)
        if current is not None and total:
            bar = _progress_bar(current, total)
            suffix = f" ({eta_text})" if eta_text else ""
            print(f"{_c(bar, '36')} [{current}/{total}] {message}{suffix}")
        else:
            suffix = f" ({eta_text})" if eta_text else ""
            print(f"{message}{suffix}")

    outputs = processor.run(config, progress=progress)
    print()
    print(_c("Finished.", "1;32"))
    for output in outputs:
        print(f"  {output}")
    return outputs


def run_true_color_styles(config: processor.ProcessorConfig) -> list[Path]:
    """Render True Color Reproduction across all three map-style cells
    (native round disk / standard flat map / Zoom Earth-style flat map)."""
    est_sec: float | None = None
    try:
        est = processor.estimate_true_color_set_time(config)
        est_sec = est.total_seconds
        print(_c(f"Estimated total time: {est.format_breakdown()}", "1;32"))
    except Exception:
        pass
    eta_estimator = processor.ProgressEtaEstimator()
    eta_estimator.start_run(estimated_total_seconds=est_sec)

    def progress(message: str, current: int | None, total: int | None) -> None:
        eta_text = eta_estimator.update(message, current, total)
        if not eta_text and (current is None or not total):
            eta_text = eta_estimator.format_live_eta(message, current, total)
        if current is not None and total:
            bar = _progress_bar(current, total)
            suffix = f" ({eta_text})" if eta_text else ""
            print(f"{_c(bar, '36')} [{current}/{total}] {message}{suffix}")
        else:
            suffix = f" ({eta_text})" if eta_text else ""
            print(f"{message}{suffix}")

    count = len(processor.TRUE_COLOR_STYLE_SET)
    print(
        f"Rendering True Color Reproduction in {count} cells: native round disk, "
        "standard flat map, and Zoom Earth-style flat map.\n"
    )
    outputs = processor.run_true_color_style_set(config, progress=progress)
    print()
    print(_c("Finished. Outputs:", "1;32"))
    for output in outputs:
        print(f"  {output}")
    return outputs


def interactive_menu(config: processor.ProcessorConfig) -> int:
    while True:
        width = terminal_width()
        eq_rule = "=" * width
        dash_rule = "-" * width
        banner = f"{processor.app_version_label()} CLI"
        view_desc = (
            f"flat ({processor.output_quality_for_resolution(config.flat_resolution_deg)})"
            if processor.is_flat_map(config)
            else "native disk"
        )
        try:
            est_short = processor.estimate_run_time(config).format_short()
        except Exception:
            est_short = "—"
        summary_line = (
            f"{config.composite_choice} | {config.mode} | {view_desc} | "
            f"RAM {config.ram_limit_gb:g} GiB | Est. {est_short}"
        )
        print()
        print(_c(eq_rule, "36"))
        print(_c(f"  {banner}", "1;36"))
        for wrapped in textwrap.wrap(summary_line, width=max(32, width - 4)):
            print(_c(f"  {wrapped}", "2"))
        print(_c(eq_rule, "36"))
        print(f"  {_c('1.', '1;36')} Review current settings")
        print(f"  {_c('2.', '1;36')} Edit basic settings")
        print(f"  {_c('3.', '1;36')} Edit advanced settings")
        print(f"  {_c('4.', '1;36')} Check environment")
        print(f"  {_c('5.', '1;32')} Run processor ({est_short})")
        print(f"  {_c('6.', '1;33')} Render 3 true color styles (native / flat / Zoom Earth)")
        print(f"  {_c('7.', '1;36')} Update program (from GitHub main branch)")
        print(f"  {_c('8.', '2')} Exit  (or q)")
        for wrapped_tools in textwrap.wrap(
            "Tools: [b] Browse AWS scans  [p] Region preset  [t] Center storm  [c] Clear cache",
            width=max(32, width - 4),
        ):
            print(_c(f"  {wrapped_tools}", "2"))
        print(_c(dash_rule, "2"))
        try:
            choice = input("Choose an option: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if choice == "1":
            print_config(config)
        elif choice == "2":
            config = edit_basic_settings(config)
        elif choice == "3":
            config = edit_advanced_settings(config)
        elif choice == "4":
            code = run_environment_check()
            if code != 0:
                print(_c(f"Environment check exited with code {code}.", "33"))
        elif choice == "5":
            print_config(config)
            try:
                confirm = input("Run with these settings? [y/N]: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                continue
            if confirm in {"y", "yes"}:
                try:
                    run_processor(config)
                except Exception as exc:  # noqa: BLE001 - keep the menu alive
                    print(_c(f"Run failed: {exc}", "1;31"))
        elif choice == "6":
            try:
                confirm = input(
                    "Render all 3 true color styles now? This can take a while. [y/N]: "
                ).strip().lower()
            except (EOFError, KeyboardInterrupt):
                print()
                continue
            if confirm in {"y", "yes"}:
                try:
                    run_true_color_styles(config)
                except Exception as exc:  # noqa: BLE001 - keep the menu alive
                    print(_c(f"Render failed: {exc}", "1;31"))
        elif choice == "7":
            run_self_update()
        elif choice == "b":
            try:
                sat_id = processor.sat_id_from_himawari_source(config.user_url)
                choices = processor.find_recent_fldk_scan_choices(sat_id=sat_id, limit=16)
                if not choices:
                    print("No recent FLDK scans found.")
                else:
                    labels = [c.label for c in choices]
                    picked = prompt_choice(f"Recent {sat_id} scans", labels[0], labels)
                    match = next((c for c in choices if c.label == picked), None)
                    if match is not None:
                        config = processor.replace(config, user_url=match.url)
                        print(_c(f"Selected scan {match.timestamp}.", "1;32"))
            except Exception as exc:  # noqa: BLE001
                print(_c(f"Scan lookup failed: {exc}", "1;31"))
        elif choice == "p":
            names = [processor.AREA_PRESET_FULL_DISK, *list(processor.AREA_PRESETS.keys())]
            picked = prompt_choice("Region preset", processor.AREA_PRESET_FULL_DISK, names)
            if picked == processor.AREA_PRESET_FULL_DISK:
                config = processor.replace(config, map_view="native", zoom_earth_style=False)
            elif picked in processor.AREA_PRESETS:
                min_lat, max_lat, min_lon, max_lon = processor.AREA_PRESETS[picked]
                config = processor.replace(
                    config,
                    map_view="flat",
                    flat_min_lat=float(min_lat),
                    flat_max_lat=float(max_lat),
                    flat_min_lon=float(min_lon),
                    flat_max_lon=float(max_lon),
                )
            print(_c(f"Applied region preset: {picked}", "1;32"))
        elif choice == "t":
            try:
                config, summary = processor.center_config_on_active_typhoon(config)
                print(_c(summary, "1;32"))
            except Exception as exc:  # noqa: BLE001
                print(_c(f"Center on storm failed: {exc}", "33"))
        elif choice == "c":
            stats = processor.inspect_temp_cache()
            print(f"Temp cache: {stats.format_summary()}")
            if stats.file_count > 0:
                confirm = input("Clear all cached segment files? [y/N]: ").strip().lower()
                if confirm in {"y", "yes"}:
                    removed, freed = processor.clear_temp_cache()
                    print(_c(f"Cleared {removed:,} file(s) ({freed / (1024**2):.1f} MiB freed).", "1;32"))
        elif choice in {"8", "0", "q", "quit", "exit"}:
            return 0
        else:
            print(_c("Choose a number from 1 to 8.", "33"))


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(format_version_report())
        return 0

    if args.update:
        return run_self_update()

    if getattr(args, "list_regions", False):
        print(f"  {processor.AREA_PRESET_FULL_DISK}")
        for name, (min_lat, max_lat, min_lon, max_lon) in processor.AREA_PRESETS.items():
            print(f"  {name:<26}  lat {min_lat:g}..{max_lat:g}, lon {min_lon:g}..{max_lon:g}")
        return 0

    set_output_dir(args.output_dir)
    set_temp_dir(args.temp_dir)

    if getattr(args, "cache_status", False):
        print(processor.inspect_temp_cache().format_summary())
        return 0

    if getattr(args, "clear_cache", False):
        removed, freed = processor.clear_temp_cache()
        print(f"Cleared {removed:,} cached file(s) ({freed / (1024**2):.1f} MiB freed).")
        return 0

    config = config_from_args(args)

    if getattr(args, "browse_scans", False):
        sat_id = processor.sat_id_from_himawari_source(config.user_url)
        choices = processor.find_recent_fldk_scan_choices(sat_id=sat_id, limit=20)
        for idx, c in enumerate(choices, start=1):
            print(f"  {idx:2d}. {c.label}  |  {c.url}")
        return 0

    if getattr(args, "center_typhoon", None) is not None:
        config, summary = processor.center_config_on_active_typhoon(
            config, storm_query=str(args.center_typhoon or "")
        )
        print(_c(summary, "1;32"))

    if getattr(args, "estimate", False):
        summary = processor.build_run_summary(config)
        print(summary.display_text())
        return 0

    if args.check_env:
        code = run_environment_check()
        if code != 0 and not args.run and not args.menu:
            return code

    if getattr(args, "batch_products", None):
        jobs = processor.himawari_batch.build_product_batch_jobs(
            list(args.batch_products),
            regions=list(args.batch_regions) if getattr(args, "batch_regions", None) else None,
            area_presets=processor.AREA_PRESETS,
        )
        est_sec: float | None = None
        try:
            est = processor.estimate_batch_time(config, jobs)
            est_sec = est.total_seconds
            print(_c(f"Estimated total batch time: {est.format_breakdown()}", "1;32"))
        except Exception:
            pass
        eta_estimator = processor.ProgressEtaEstimator()
        eta_estimator.start_run(estimated_total_seconds=est_sec)

        def batch_progress(message: str, current: int | None, total: int | None) -> None:
            eta_text = eta_estimator.update(message, current, total)
            if current is not None and total:
                bar = _progress_bar(current, total)
                suffix = f" ({eta_text})" if eta_text else ""
                print(f"{_c(bar, '36')} [{current}/{total}] {message}{suffix}")
            else:
                print(message)

        res = processor.run_batch_render(config, jobs, progress=batch_progress)
        print()
        print(_c(f"Batch complete: {len(res.outputs)} output(s), {len(res.errors)} error(s).", "1;32" if res.ok else "33"))
        for out in res.outputs:
            print(f"  {out}")
        for lbl, err in res.errors:
            print(_c(f"  [ERROR] {lbl}: {err}", "1;31"))
        return 0 if res.ok else 1

    if getattr(args, "watch", False):
        opts = processor.himawari_watch.WatchOptions(
            poll_interval_seconds=max(30, int(args.watch_interval)),
            max_iterations=max(0, int(args.watch_max_polls)),
            set_wallpaper=bool(args.watch_wallpaper),
            rolling_timelapse=bool(args.watch_rolling),
            sat_id=processor.sat_id_from_himawari_source(config.user_url),
        )
        print(_c(f"Starting Live Watch (poll every {opts.poll_interval_seconds}s). Press Ctrl+C to stop.", "1;36"))
        try:
            outs = processor.run_watch_mode(
                config,
                options=opts,
                progress=lambda msg, cur, tot: print(f"  {msg}"),
            )
            print(_c(f"Live Watch ended ({len(outs)} scan(s) rendered).", "1;32"))
            return 0
        except KeyboardInterrupt:
            print("\nLive Watch stopped.")
            return 0

    if args.true_color_set:
        run_true_color_styles(config)
        return 0

    if args.run:
        run_processor(config)
        return 0

    provided_args = sys.argv[1:] if argv is None else argv
    if args.menu or not provided_args:
        return interactive_menu(config)

    print_config(config)
    print()
    print(
        "No processing started. Use --run to run once, --true-color-set for the "
        "3-style (native / flat / Zoom Earth) true-color batch, or --menu for the "
        "guided CLI."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
