"""Live auto-polling ("Watch Latest") loop for real-time Himawari-8/9 updates.

Polls NOAA AWS S3 for new 10-minute Full Disk scans, renders each new scan
automatically, optionally updates the desktop wallpaper, and optionally builds
a rolling animation from the newest rendered frames.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable

from himawari import cache as cache_mod
from himawari import export as export_mod


@dataclass
class WatchOptions:
    poll_interval_seconds: int = 600
    max_iterations: int = 0          # 0 = run until canceled / Ctrl+C
    set_wallpaper: bool = False
    rolling_timelapse: bool = False
    rolling_frames: int = 18
    sat_id: str = "HS_H09"


def _interruptible_sleep(
    seconds: float,
    cancel_event: threading.Event | None,
    sleep_fn: Callable[[float], None],
) -> bool:
    """Sleep in short slices; return False if canceled before completion."""
    remaining = max(0.0, float(seconds))
    while remaining > 0.0:
        if cancel_event is not None and cancel_event.is_set():
            return False
        step = min(1.0, remaining)
        sleep_fn(step)
        remaining -= step
    return not (cancel_event is not None and cancel_event.is_set())


def run_watch_loop(
    processor_mod: Any,
    base_config: Any,
    options: WatchOptions | None = None,
    progress: Callable[[str, int | None, int | None], None] | None = None,
    cancel_event: threading.Event | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> list[Path]:
    """Continuously watch NOAA AWS for new Himawari scans and render them."""
    opts = options or WatchOptions()
    sat_id = opts.sat_id or processor_mod.sat_id_from_himawari_source(base_config.user_url)
    poll_s = max(30, int(opts.poll_interval_seconds))
    last_timestamp: str | None = None
    rendered_outputs: list[Path] = []
    rolling_frame_paths: list[Path] = []
    iteration = 0

    def emit(msg: str, cur: int | None = None, tot: int | None = None) -> None:
        if progress is not None:
            progress(msg, cur, tot)

    while True:
        if cancel_event is not None and cancel_event.is_set():
            break
        if opts.max_iterations > 0 and iteration >= opts.max_iterations:
            break
        iteration += 1
        emit(f"Watch poll #{iteration}: checking latest {sat_id} FLDK scan...")
        try:
            latest_url = processor_mod.find_latest_fldk_url(sat_id=sat_id)
            info = processor_mod.parse_url(latest_url)
        except Exception as exc:  # noqa: BLE001
            emit(f"Watch poll #{iteration} failed to check NOAA AWS: {exc}")
            if opts.max_iterations > 0 and iteration >= opts.max_iterations:
                break
            if not _interruptible_sleep(poll_s, cancel_event, sleep_fn):
                break
            continue

        if info.timestamp == last_timestamp:
            emit(f"Watch: latest scan {info.timestamp} already rendered; waiting {poll_s}s.")
        else:
            emit(f"Watch: new scan {info.timestamp} found — rendering...")
            run_cfg = replace(
                base_config,
                user_url=latest_url,
                mode="Single Image",
                auto_download=True,
            )
            try:
                outputs = processor_mod.run(run_cfg, progress=progress, cancel_event=cancel_event)
            except Exception as exc:  # noqa: BLE001
                emit(f"Watch render failed for {info.timestamp}: {exc}")
                outputs = []

            if outputs:
                last_timestamp = info.timestamp
                main_output = Path(outputs[-1])
                rendered_outputs.append(main_output)
                emit(f"Watch: rendered {main_output.name}")

                if opts.set_wallpaper and main_output.suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp"}:
                    ok, detail = export_mod.set_desktop_wallpaper(main_output)
                    emit(f"Watch wallpaper: {detail}" if ok else f"Watch wallpaper skipped: {detail}")

                if opts.rolling_timelapse and main_output.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                    rolling_frame_paths.append(main_output)
                    keep_n = max(2, int(opts.rolling_frames))
                    rolling_frame_paths = rolling_frame_paths[-keep_n:]
                    if len(rolling_frame_paths) >= 2:
                        try:
                            tl_cfg = replace(run_cfg, mode="Timelapse", delete_timelapse_frames=False)
                            tl_out = processor_mod.assemble_timelapse(
                                rolling_frame_paths,
                                info,
                                config=tl_cfg,
                                progress=progress,
                                cancel_event=cancel_event,
                            )
                            emit(f"Watch rolling timelapse updated: {tl_out.name}")
                        except Exception as exc:  # noqa: BLE001
                            emit(f"Watch rolling timelapse skipped: {exc}")

                max_cache_gb = float(getattr(base_config, "max_temp_cache_gb", 0.0) or 0.0)
                if max_cache_gb > 0:
                    removed, freed = cache_mod.prune_cache_to_budget(processor_mod.TEMP_DIR, max_cache_gb)
                    if removed:
                        emit(f"Watch cache pruned {removed} file(s) ({freed / (1024**2):.1f} MiB freed).")

        if opts.max_iterations > 0 and iteration >= opts.max_iterations:
            break
        if not _interruptible_sleep(poll_s, cancel_event, sleep_fn):
            break

    return rendered_outputs
