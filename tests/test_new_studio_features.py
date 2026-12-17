"""Comprehensive unit tests for all new Himawari Studio features & modular package."""

from __future__ import annotations

import bz2
import json
import os
import threading
import tkinter as tk
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pytest
import xarray as xr
from PIL import Image
from pyresample.geometry import AreaDefinition

import himawari_cli as cli
import himawari_lowram_processor as h
import himawari_tui as tui
from himawari import batch, cache, colormaps, composites, export, hud, storm, viewer, watch


def _test_area(w: int = 240, h_px: int = 160) -> AreaDefinition:
    extent = h.web_mercator_extent(5.0, 30.0, 120.0, 150.0)
    return AreaDefinition("test_area", "Test Area", "webmerc", h.WEB_MERCATOR_PROJ4, w, h_px, extent)


# ---------------------------------------------------------------------------
# 1. Meteorological IR Colormaps & Temperature Colorbar
# ---------------------------------------------------------------------------
def test_ir_colormap_luts_and_eligibility():
    for name in colormaps.IR_COLORMAPS:
        lut = colormaps.build_ir_lut(name)
        assert lut.shape == (256, 3)
        assert lut.dtype == np.uint8
        if name != "none":
            # Must produce chromatic (non-grayscale) entries somewhere along the ramp
            assert not np.array_equal(lut[:, 0], lut[:, 2])

    assert colormaps.is_ir_colormap_product("B13 (Infrared Window)", h.SINGLE_BAND_LABELS)
    assert colormaps.is_ir_colormap_product("B08 (Water Vapor)", h.SINGLE_BAND_LABELS)
    assert not colormaps.is_ir_colormap_product("True Color Reproduction Image", h.SINGLE_BAND_LABELS)
    assert not colormaps.is_ir_colormap_product("B03 (Red Visible)", h.SINGLE_BAND_LABELS)


def test_ir_colormap_respects_valid_mask_and_promotes_grayscale_png(tmp_path):
    # Create a grayscale ("L") gradient PNG simulating a single-band B13 output
    grad = np.tile(np.linspace(0, 255, 240, dtype=np.uint8), (160, 1))
    png_path = tmp_path / "b13_gray.png"
    Image.fromarray(grad, mode="L").save(png_path)

    cfg = h.replace(
        h.default_config(),
        composite_choice="B13 (Infrared Window)",
        map_view="flat",
        ir_colormap="dvorak_bd",
        add_ir_colorbar=True,
    )
    assert h.should_style_output(cfg, cfg.composite_choice) is True

    valid_mask = np.ones((160, 240), dtype=bool)
    valid_mask[:20, :20] = False
    area = _test_area(240, 160)
    h.style_flat_map_raster_file(
        png_path,
        area,
        cfg,
        datetime(2024, 7, 25, 4, 0),
        cfg.composite_choice,
        valid_mask=valid_mask,
        native=False,
    )

    with Image.open(png_path) as out_img:
        assert out_img.mode in {"RGB", "RGBA"}
        arr = np.asarray(out_img.convert("RGB"))
        # Chromatic pixels present in the Dvorak cold cloud region (right side)
        cold_strip = arr[80, 180:230]
        assert int(np.abs(cold_strip[:, 0].astype(int) - cold_strip[:, 2].astype(int)).max()) > 30
        # Masked corner untouched (stays near grayscale 0)
        assert int(arr[5, 5].max()) < 40


# ---------------------------------------------------------------------------
# 2. Operational RGB Weather Composites (Day Cloud Phase & Volcanic Ash)
# ---------------------------------------------------------------------------
def test_new_operational_rgb_composites_registered_and_accurate():
    assert "Day Cloud Phase Distinction RGB" in h.COMPOSITE_BANDS
    assert "Volcanic Ash RGB" in h.COMPOSITE_BANDS
    assert "Day Cloud Phase Distinction RGB" in h.DAY_ONLY_COMPOSITES
    assert h.NIGHT_FALLBACK_MAP["Day Cloud Phase Distinction RGB"] == "Night Microphysics RGB"

    # Synthetic 4x4 scene: top row = cold ice cloud, bottom row = warm clear ocean
    b03 = xr.DataArray(np.array([[75.0, 75.0], [2.0, 2.0]], dtype=np.float32), dims=("y", "x"))
    b05 = xr.DataArray(np.array([[5.0, 5.0], [2.0, 2.0]], dtype=np.float32), dims=("y", "x"))
    b13 = xr.DataArray(np.array([[220.0, 220.0], [295.0, 295.0]], dtype=np.float32), dims=("y", "x"))
    phase_rgb = composites.create_day_cloud_phase_rgb(b03, b05, b13)
    assert phase_rgb.dtype == np.uint8
    assert phase_rgb.shape == (3, 2, 2)
    assert phase_rgb.attrs["mode"] == "RGB"
    # Cold thick ice top -> high R (cold B13), high G (bright B03), low B (ice absorbs 1.6um) -> yellow/green!
    assert int(phase_rgb.sel(bands="R").values[0, 0]) > 240
    assert int(phase_rgb.sel(bands="G").values[0, 0]) > 230
    assert int(phase_rgb.sel(bands="B").values[0, 0]) < 30

    # Volcanic Ash RGB: silicate ash has positive B15 - B13, SO2 has positive B14 - B11
    b11 = xr.DataArray(np.array([[270.0, 270.0], [270.0, 270.0]], dtype=np.float32), dims=("y", "x"))
    b13_v = xr.DataArray(np.array([[260.0, 260.0], [295.0, 295.0]], dtype=np.float32), dims=("y", "x"))
    b14 = xr.DataArray(np.array([[274.0, 274.0], [268.0, 268.0]], dtype=np.float32), dims=("y", "x"))
    b15 = xr.DataArray(np.array([[262.0, 262.0], [291.0, 291.0]], dtype=np.float32), dims=("y", "x"))
    ash_rgb = composites.create_volcanic_ash_rgb(b11, b13_v, b14, b15)
    assert ash_rgb.dtype == np.uint8
    assert ash_rgb.shape == (3, 2, 2)
    assert int(ash_rgb.sel(bands="R").values[0, 0]) > 240  # B15 - B13 = +2 K
    assert int(ash_rgb.sel(bands="G").values[0, 0]) > 200  # B14 - B11 = +4 K
    assert int(ash_rgb.sel(bands="B").values[1, 0]) > 200  # Warm clear surface


def test_build_custom_composite_routes_new_products():
    fake_scene = {
        "B03": xr.DataArray(np.full((4, 4), 40.0, dtype=np.float32), dims=("y", "x")),
        "B05": xr.DataArray(np.full((4, 4), 20.0, dtype=np.float32), dims=("y", "x")),
        "B11": xr.DataArray(np.full((4, 4), 275.0, dtype=np.float32), dims=("y", "x")),
        "B13": xr.DataArray(np.full((4, 4), 260.0, dtype=np.float32), dims=("y", "x")),
        "B14": xr.DataArray(np.full((4, 4), 276.0, dtype=np.float32), dims=("y", "x")),
        "B15": xr.DataArray(np.full((4, 4), 261.0, dtype=np.float32), dims=("y", "x")),
    }
    name1, ds1 = h.build_custom_composite(fake_scene, "Day Cloud Phase Distinction RGB", is_night=False)
    name2, ds2 = h.build_custom_composite(fake_scene, "Volcanic Ash RGB", is_night=False)
    assert name1 == "day_cloud_phase_distinction_rgb"
    assert name2 == "volcanic_ash_rgb"
    assert ds1.shape == (3, 4, 4)
    assert ds2.shape == (3, 4, 4)


# ---------------------------------------------------------------------------
# 3. Timestamp & Satellite HUD Watermark
# ---------------------------------------------------------------------------
def test_hud_timestamp_formatting_and_corner_rendering():
    dt = datetime(2024, 7, 25, 4, 0)
    assert hud.format_hud_timestamp(dt, 0.0) == "2024-07-25  04:00 UTC"
    assert "12:00 UTC+8" in hud.format_hud_timestamp(dt, 8.0)
    assert "09:30 UTC+5:30" in hud.format_hud_timestamp(dt, 5.5)
    assert "23:00 UTC-5" in hud.format_hud_timestamp(dt, -5.0)
    assert hud.satellite_display_name("HS_H08") == "Himawari-8 AHI"
    assert hud.satellite_display_name("HS_H09") == "Himawari-9 AHI"

    for corner in hud.HUD_POSITIONS:
        canvas = Image.new("RGBA", (640, 360), (0, 0, 0, 255))
        hud.draw_timestamp_hud(canvas, dt, "True Color Reproduction Image", tz_offset_hours=9.0, position=corner)
        arr = np.asarray(canvas)
        # Ensure non-black badge pixels were drawn in the requested quadrant
        y_slice = slice(0, 180) if "top" in corner else slice(180, 360)
        x_slice = slice(0, 320) if "left" in corner else slice(320, 640)
        assert int(arr[y_slice, x_slice, :3].max()) > 150

    native_cfg = h.replace(h.default_config(), map_view="native", add_timestamp_hud=True)
    assert h.should_style_output(native_cfg, native_cfg.composite_choice) is True


# ---------------------------------------------------------------------------
# 4. Typhoon Auto-Crop & Storm-Following Mode
# ---------------------------------------------------------------------------
def test_storm_auto_crop_and_trajectory_interpolation(tmp_path):
    # Negative longitude normalizes cleanly across dateline
    min_lat, max_lat, min_lon, max_lon = storm.compute_storm_crop_bounds(22.0, -175.0, half_span_deg=10.0)
    assert min_lat == 12.0 and max_lat == 32.0
    assert min_lon > 170.0 and max_lon > 190.0

    t0 = datetime(2024, 7, 25, 0, 0, tzinfo=UTC)
    t1 = datetime(2024, 7, 25, 6, 0, tzinfo=UTC)
    weak = h.TyphoonTrack(
        name="ALPHA",
        identifier="WP01",
        basin="WP",
        points=(h.TyphoonTrackPoint(time=t0, lat=15.0, lon=130.0, wind_kt=45.0),),
    )
    strong = h.TyphoonTrack(
        name="GAEMI",
        identifier="WP05",
        basin="WP",
        points=(
            h.TyphoonTrackPoint(time=t0, lat=20.0, lon=122.0, wind_kt=115.0),
            h.TyphoonTrackPoint(time=t1, lat=23.0, lon=120.0, wind_kt=110.0),
        ),
    )
    chosen_default = storm.find_storm_for_center([(weak, 0), (strong, 0)])
    assert chosen_default is not None and chosen_default[0].name == "GAEMI"
    chosen_query = storm.find_storm_for_center([(weak, 0), (strong, 0)], storm_query="alpha")
    assert chosen_query is not None and chosen_query[0].name == "ALPHA"

    # Naive UTC target_time interpolates cleanly against aware UTC track fixes
    mid = storm.interpolated_storm_position(strong, datetime(2024, 7, 25, 3, 0))
    assert mid is not None
    assert mid[0] == pytest.approx(21.5, abs=0.01)
    assert mid[1] == pytest.approx(121.0, abs=0.01)

    # End-to-end center_config_on_active_typhoon using local JSON file
    track_file = tmp_path / "tracks.json"
    track_file.write_text(
        json.dumps(
            {
                "storms": [
                    {
                        "name": "GAEMI",
                        "id": "WP05",
                        "basin": "WP",
                        "track": [
                            {"time": "2024-07-25T04:00:00Z", "lat": 24.5, "lon": 121.5, "wind_kt": 110}
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    cfg = h.replace(h.default_config(), typhoon_data_source=str(track_file), follow_typhoon_span_deg=12.0)
    updated, summary = h.center_config_on_active_typhoon(cfg, scan_time=datetime(2024, 7, 25, 4, 0))
    assert updated.map_view == "flat"
    assert updated.add_typhoon_tracks is True
    assert updated.flat_min_lat == pytest.approx(12.5)
    assert updated.flat_max_lat == pytest.approx(36.5)
    assert "GAEMI" in summary

    # Native view cannot enable follow_typhoon
    bad_cfg = h.replace(h.default_config(), map_view="native", follow_typhoon=True)
    with pytest.raises(ValueError, match="Storm-following"):
        h.validate_configuration(bad_cfg)


# ---------------------------------------------------------------------------
# 5. WebP / JPEG Export & Aspect Presets
# ---------------------------------------------------------------------------
def test_export_jpeg_webp_and_aspect_preset(tmp_path):
    src_png = tmp_path / "sample.png"
    Image.new("RGBA", (600, 600), (40, 120, 200, 255)).save(src_png)

    # Convert to WebP + 16:9 Full HD crop
    webp_out = export.finalize_raster_export(
        src_png,
        target_format="webp",
        quality=85,
        aspect_preset="16:9 Full HD (1920x1080)",
    )
    assert webp_out.suffix == ".webp"
    assert webp_out.is_file()
    assert not src_png.exists()
    with Image.open(webp_out) as img:
        assert img.size == (1920, 1080)

    # safe_preview_metadata allows .webp
    meta = h.safe_preview_metadata(webp_out)
    assert meta.exists and meta.supported_preview and meta.dimensions == (1920, 1080)

    # Convert another PNG to JPEG
    src_png2 = tmp_path / "sample2.png"
    Image.new("RGBA", (400, 200), (200, 80, 40, 255)).save(src_png2)
    jpg_out = export.finalize_raster_export(src_png2, target_format="jpg", quality=90)
    assert jpg_out.suffix == ".jpg"
    assert jpg_out.is_file()
    with Image.open(jpg_out) as img:
        assert img.mode == "RGB"
        assert img.size == (400, 200)

    # GeoTIFF outputs stay untouched
    tif_path = tmp_path / "keep.tif"
    tif_path.write_bytes(b"fake-tif")
    assert export.finalize_raster_export(tif_path, target_format="jpg") == tif_path


def test_validation_accepts_and_rejects_new_fields():
    for fmt in ("png", "jpg", "webp", "tif"):
        cfg = h.replace(h.default_config(), image_format=fmt, ir_colormap="dvorak_bd", add_timestamp_hud=True)
        h.validate_configuration(cfg)
        assert not h.setup_configuration_errors(cfg)

    for bad_kwargs in (
        {"image_quality": 10},
        {"ir_colormap": "not_a_palette"},
        {"hud_position": "center"},
        {"hud_tz_offset_hours": 25.0},
        {"export_aspect_preset": "42:7 Cinema"},
        {"follow_typhoon_span_deg": 0.5},
        {"max_temp_cache_gb": -1.0},
    ):
        cfg = h.replace(h.default_config(), **bad_kwargs)
        with pytest.raises(ValueError):
            h.validate_configuration(cfg)
        assert h.setup_configuration_errors(cfg)


# ---------------------------------------------------------------------------
# 6. Temp Cache Manager & Parallel .bz2 Decompression
# ---------------------------------------------------------------------------
def test_cache_inspect_prune_clear_and_parallel_bz2(tmp_path):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    old_f = cache_dir / "old.dat"
    new_f = cache_dir / "new.dat"
    part_f = cache_dir / "partial.part"
    old_f.write_bytes(b"a" * 2048)
    new_f.write_bytes(b"b" * 2048)
    part_f.write_bytes(b"c" * 512)
    os.utime(old_f, (1_000_000, 1_000_000))
    os.utime(new_f, (2_000_000, 2_000_000))
    os.utime(part_f, (1_500_000, 1_500_000))

    stats = cache.inspect_cache(cache_dir)
    assert stats.file_count == 3
    assert stats.part_files == 1
    assert stats.total_bytes == 4608

    # Prune down to 3 KiB budget -> deletes oldest (old.dat), keeps new.dat
    removed, freed = cache.prune_cache_to_budget(cache_dir, max_gb=3000 / float(1024**3))
    assert removed >= 1
    assert freed >= 2048
    assert not old_f.exists()
    assert new_f.exists()

    removed_all, _freed_all = cache.clear_cache(cache_dir)
    assert removed_all >= 1
    assert cache.inspect_cache(cache_dir).file_count == 0

    # Parallel .bz2 decompression + import_local_hsd_segments integration
    src_dir = tmp_path / "local_bz2"
    src_dir.mkdir()
    bz2_paths = []
    for seg in (1, 2, 3):
        p = src_dir / f"HS_H09_20240725_0400_B13_FLDK_R20_S{seg:02d}10.DAT.bz2"
        p.write_bytes(bz2.compress(f"segment-{seg}-payload".encode("utf-8")))
        bz2_paths.append(p)

    dest_temp = tmp_path / "imported_temp"
    res = h.import_local_hsd_segments(bz2_paths, dest_temp)
    assert len(res.imported_paths) == 3
    assert res.bands == ("B13",)
    for seg, out_p in enumerate(sorted(res.imported_paths), start=1):
        assert out_p.read_text(encoding="utf-8") == f"segment-{seg}-payload"

    # Second import reuses already-decompressed files
    res2 = h.import_local_hsd_segments(bz2_paths, dest_temp)
    assert len(res2.reused_paths) == 3
    assert len(res2.imported_paths) == 0


# ---------------------------------------------------------------------------
# 7. Live Watch Mode & 8. Multi-Product / Multi-Region Batch Queue
# ---------------------------------------------------------------------------
def test_watch_loop_dedup_wallpaper_and_cancel(tmp_path):
    out1 = tmp_path / "scan1.png"
    out2 = tmp_path / "scan2.png"
    Image.new("RGB", (64, 64), (10, 20, 30)).save(out1)
    Image.new("RGB", (64, 64), (40, 50, 60)).save(out2)

    urls = iter(
        [
            "https://noaa-himawari9.s3.amazonaws.com/AHI-L1b-FLDK/2024/07/25/0400/HS_H09_20240725_0400_B01_FLDK_R10_S0110.DAT.bz2",
            "https://noaa-himawari9.s3.amazonaws.com/AHI-L1b-FLDK/2024/07/25/0400/HS_H09_20240725_0400_B01_FLDK_R10_S0110.DAT.bz2",  # duplicate -> skip
            "https://noaa-himawari9.s3.amazonaws.com/AHI-L1b-FLDK/2024/07/25/0410/HS_H09_20240725_0410_B01_FLDK_R10_S0110.DAT.bz2",
        ]
    )
    rendered = iter([[out1], [out2]])
    fake_proc = mock.MagicMock()
    fake_proc.TEMP_DIR = tmp_path
    fake_proc.sat_id_from_himawari_source.return_value = "HS_H09"
    fake_proc.find_latest_fldk_url.side_effect = lambda sat_id="HS_H09": next(urls)
    fake_proc.parse_url.side_effect = h.parse_url
    fake_proc.run.side_effect = lambda cfg, progress=None, cancel_event=None: next(rendered)
    fake_proc.assemble_timelapse.return_value = tmp_path / "rolling.gif"

    opts = watch.WatchOptions(
        poll_interval_seconds=30,
        max_iterations=3,
        set_wallpaper=True,
        rolling_timelapse=True,
    )
    with mock.patch.object(export, "set_desktop_wallpaper", return_value=(True, "ok")) as mock_wp:
        outs = watch.run_watch_loop(
            fake_proc,
            h.default_config(),
            options=opts,
            sleep_fn=lambda _s: None,
        )
    assert outs == [out1, out2]
    assert fake_proc.run.call_count == 2  # skipped duplicate poll #2
    assert mock_wp.call_count == 2
    assert fake_proc.assemble_timelapse.call_count == 1

    # Immediate cancel skips polling cleanly
    ev = threading.Event()
    ev.set()
    assert watch.run_watch_loop(fake_proc, h.default_config(), options=opts, cancel_event=ev) == []


def test_batch_queue_builds_jobs_and_continues_on_error(tmp_path):
    jobs = batch.build_product_batch_jobs(
        ["True Color Reproduction Image", "B13 (Infrared Window)"],
        regions=["Australia"],
        area_presets=h.AREA_PRESETS,
    )
    assert len(jobs) == 2
    assert jobs[0].overrides["map_view"] == "flat"
    assert jobs[0].overrides["flat_min_lat"] == h.AREA_PRESETS["Australia"][0]

    out_ok = tmp_path / "ok.png"
    out_ok.write_bytes(b"ok")
    call_num = {"n": 0}

    def fake_run(cfg, progress=None, cancel_event=None):
        call_num["n"] += 1
        if call_num["n"] == 1:
            return [out_ok]
        raise RuntimeError("simulated network error")

    fake_proc = mock.MagicMock()
    fake_proc.OUTPUT_TEMPLATE = h.OUTPUT_TEMPLATE
    fake_proc.ProcessingCancelled = h.ProcessingCancelled
    fake_proc.run.side_effect = fake_run

    res = batch.run_batch_queue(fake_proc, h.default_config(), jobs)
    assert res.outputs == [out_ok]
    assert len(res.errors) == 1
    assert not res.ok


# ---------------------------------------------------------------------------
# 9. Interactive Tk Viewers (Zoom/Pan Quick Look & Split-Slider Compare)
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def tk_root():
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


def test_interactive_viewer_and_compare_dialog_lifecycle(tmp_path, tk_root):
    img1 = tmp_path / "left.png"
    img2 = tmp_path / "right.png"
    Image.new("RGB", (320, 200), (20, 60, 140)).save(img1)
    Image.new("RGB", (320, 200), (200, 60, 20)).save(img2)

    destroyed = {"called": False}
    iv = viewer.InteractiveImageViewer(
        tk_root,
        img1,
        h.UI_COLORS,
        h.UI_FONT_FAMILY,
        h.apply_window_background,
        on_destroy_cb=lambda: destroyed.__setitem__("called", True),
    )
    iv.fit_to_window()
    iv.step_zoom(1.25)
    assert iv._zoom > 0
    iv.window.destroy()
    tk_root.update_idletasks()
    assert destroyed["called"] is True
    assert iv._base_image is None

    cmp_dlg = viewer.StyleCompareDialog(
        tk_root,
        img1,
        img2,
        h.UI_COLORS,
        h.UI_FONT_FAMILY,
        h.apply_window_background,
        max_dim=400,
    )
    cmp_dlg._split_ratio = 0.25
    cmp_dlg._redraw()
    cmp_dlg.window.destroy()
    tk_root.update_idletasks()
    assert cmp_dlg._left_img is None
    assert cmp_dlg._right_img is None


# ---------------------------------------------------------------------------
# 10. CLI & TUI New Feature Integration
# ---------------------------------------------------------------------------
def test_cli_new_flags_and_region_preset(tmp_path, capsys):
    parser = cli.build_parser()
    args = parser.parse_args(
        [
            "--region",
            "Australia",
            "--image-format",
            "webp",
            "--image-quality",
            "88",
            "--export-aspect",
            "16:9 Full HD (1920x1080)",
            "--timestamp-hud",
            "yes",
            "--hud-tz-offset",
            "8",
            "--hud-position",
            "top-right",
            "--ir-colormap",
            "dvorak_bd",
            "--ir-colorbar",
            "yes",
            "--follow-typhoon",
            "yes",
            "--follow-typhoon-span",
            "15",
            "--max-cache-gb",
            "5.0",
        ]
    )
    cfg = cli.config_from_args(args)
    assert cfg.map_view == "flat"
    assert cfg.flat_min_lat == h.AREA_PRESETS["Australia"][0]
    assert cfg.image_format == "webp"
    assert cfg.image_quality == 88
    assert cfg.add_timestamp_hud is True
    assert cfg.hud_tz_offset_hours == 8.0
    assert cfg.hud_position == "top-right"
    assert cfg.ir_colormap == "dvorak_bd"
    assert cfg.add_ir_colorbar is True
    assert cfg.follow_typhoon is True
    assert cfg.follow_typhoon_span_deg == 15.0
    assert cfg.max_temp_cache_gb == 5.0

    # Utility subcommands exit 0 cleanly
    assert cli.main(["--list-regions"]) == 0
    assert "Australia" in capsys.readouterr().out

    temp_dir = tmp_path / "cli_cache"
    temp_dir.mkdir()
    (temp_dir / "x.dat").write_bytes(b"123456")
    assert cli.main(["--temp-dir", str(temp_dir), "--cache-status"]) == 0
    assert "1 file(s)" in capsys.readouterr().out
    assert cli.main(["--temp-dir", str(temp_dir), "--clear-cache"]) == 0
    assert "Cleared 1" in capsys.readouterr().out


def test_tui_new_fields_and_region_preset():
    screens = tui.build_screens(h)
    attrs = {f.attr for _title, fields in screens for f in fields}
    for expected in (
        "image_quality",
        "export_aspect_preset",
        "ir_colormap",
        "add_ir_colorbar",
        "add_timestamp_hud",
        "hud_tz_offset_hours",
        "hud_position",
        "follow_typhoon",
        "follow_typhoon_span_deg",
        "max_temp_cache_gb",
    ):
        assert expected in attrs

    state = tui.TuiState(h)
    msg = tui.apply_region_preset_to_state(state, "Australia")
    assert "Australia" in msg
    assert state.values["map_view"] == "flat"
    assert state.values["flat_min_lat"] == h.AREA_PRESETS["Australia"][0]
    msg_disk = tui.apply_region_preset_to_state(state, h.AREA_PRESET_FULL_DISK)
    assert "native" in msg_disk
    assert state.values["map_view"] == "native"


# ---------------------------------------------------------------------------
# 11. Time Estimates (Engine, CLI, TUI, GUI) & Responsive Layout Fixes
# ---------------------------------------------------------------------------
def test_cache_aware_time_estimates_and_live_eta(tmp_path):
    cfg = h.replace(
        h.default_config(),
        composite_choice="B13 (Infrared Window)",
        map_view="flat",
        flat_min_lat=5.0,
        flat_max_lat=25.0,
        flat_min_lon=115.0,
        flat_max_lon=140.0,
    )
    est_cold = h.estimate_run_time(cfg, temp_dir=tmp_path)
    assert est_cold.total_seconds > 0
    assert est_cold.missing_segments == est_cold.total_segments
    assert est_cold.cached_segments == 0
    assert "download" in est_cold.format_breakdown()

    # Pre-populate all required .DAT segments in temp_dir -> download time drops to 0
    info = h.parse_url(cfg.user_url)
    dt = datetime.strptime(info.timestamp, "%Y%m%d_%H%M")
    segs = h.segments_for_flat_bounds(info, cfg)
    for task in h.make_download_tasks(info, dt, ("B13",), tmp_path, segment_numbers=segs):
        task.destination.parent.mkdir(parents=True, exist_ok=True)
        task.destination.write_bytes(b"cached-hsd")

    est_warm = h.estimate_run_time(cfg, temp_dir=tmp_path)
    assert est_warm.cached_segments == est_warm.total_segments
    assert est_warm.missing_segments == 0
    assert est_warm.download_seconds == 0.0
    assert est_warm.total_seconds < est_cold.total_seconds
    assert "cached" in est_warm.format_breakdown()

    # 3 TC styles & batch estimates share downloaded segments cleanly
    tc_est = h.estimate_true_color_set_time(cfg, temp_dir=tmp_path)
    assert tc_est.frames == 3
    assert tc_est.total_seconds > 0

    jobs = batch.build_product_batch_jobs(
        ["B13 (Infrared Window)", "B08 (Water Vapor)"],
        regions=["Australia"],
        area_presets=h.AREA_PRESETS,
    )
    batch_est = h.estimate_batch_time(cfg, jobs, temp_dir=tmp_path)
    assert batch_est.frames == 2
    assert batch_est.total_seconds > 0

    # ProgressEtaEstimator live status during non-numeric phases
    now = {"t": 100.0}
    eta = h.ProgressEtaEstimator(clock=lambda: now["t"])
    eta.start_run(estimated_total_seconds=90.0)
    assert eta.format_live_eta("Loading", None, None) is None  # captures run start at t=100
    now["t"] = 115.0
    live = eta.format_live_eta("Resampling", None, None)
    assert live is not None
    assert "elapsed 15s" in live
    assert "left" in live


def test_cli_estimate_flag_and_responsive_widths(capsys):
    assert cli.main(["--estimate", "--composite", "B13 (Infrared Window)"]) == 0
    out = capsys.readouterr().out
    assert "Estimated time:" in out

    with mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((50, 24))):
        w_narrow = cli.terminal_width()
        bar_narrow = cli._progress_bar(5, 10)
    with mock.patch("shutil.get_terminal_size", return_value=os.terminal_size((140, 40))):
        w_wide = cli.terminal_width()
        bar_wide = cli._progress_bar(5, 10)
    assert w_narrow < w_wide
    assert len(bar_narrow) < len(bar_wide)


def test_tui_responsive_dashboard_layout_and_time_estimate(tmp_path):
    wide = tui.compute_dashboard_layout(32, 120, top=2)
    assert wide["mode"] == "split"
    assert wide["nav_w"] >= 36
    assert wide["right_w"] >= 24

    narrow = tui.compute_dashboard_layout(26, 72, top=2)
    assert narrow["mode"] == "stacked"
    assert narrow["summary_h"] == 5

    tiny = tui.compute_dashboard_layout(14, 60, top=2)
    assert tiny["mode"] == "compact"

    state = tui.TuiState(h)
    state.output_dir = tmp_path / "out"
    state.temp_dir = tmp_path / "tmp"
    summary = tui.build_dashboard_summary(state)
    assert summary["est_time"].startswith("~")
    assert "render" in summary["est_detail"]


def test_responsive_button_bar_wraps_on_narrow_width(tk_root):
    holder = tk.Toplevel(tk_root)
    holder.withdraw()
    try:
        bar = h._ResponsiveButtonBar(holder, hgap=6, vgap=5)
        btns = [bar.add(tk.Button(bar, text=f"Action {i}", width=14)) for i in range(6)]
        bar.pack(fill="x")
        holder.update_idletasks()

        bar.reflow(1200)
        wide_rows = {int(b.grid_info()["row"]) for b in btns}
        assert wide_rows == {0}

        bar.reflow(260)
        narrow_rows = {int(b.grid_info()["row"]) for b in btns}
        assert len(narrow_rows) >= 2
    finally:
        holder.destroy()


# ---------------------------------------------------------------------------
# 12. Engine Crash & Speed Regression Fixes (Scene.clear, Satpy TCR, Night Check)
# ---------------------------------------------------------------------------
def test_release_scene_like_handles_satpy_scene_without_clear():
    from satpy import Scene

    scn = Scene()
    assert not hasattr(scn, "clear")
    # Must never raise AttributeError on a real Satpy Scene
    h._release_scene_like(scn)
    d = {"B13": 123}
    h._release_scene_like(d)
    assert d == {}


def test_resample_scene_low_ram_clears_dataset_filter_for_uncomputed_composite():
    from satpy import Scene

    scn = Scene()
    cfg = h.replace(h.default_config(), map_view="native", resampler="native")
    with mock.patch.object(scn, "resample", return_value=scn) as mock_resample:
        h.resample_scene_low_ram(
            scn,
            _test_area(),
            cfg,
            datasets=["true_color_reproduction", "B03", "B13"],
        )
    mock_resample.assert_called_once()
    # Because true_color_reproduction is not yet in scn._datasets, datasets=None is passed
    assert mock_resample.call_args.kwargs["datasets"] is None


def test_native_night_check_uses_fast_strided_slice_without_resample():
    # Simulate a 2048x2048 native B03 reflectance DataArray -> should stride without KD-tree resample!
    raw_b03 = xr.DataArray(np.full((2048, 2048), 55.0, dtype=np.float32), dims=("y", "x"))
    fake_scene = mock.MagicMock()
    fake_scene.__getitem__.return_value = raw_b03
    area = _test_area(2048, 2048)

    is_dark = h.is_visible_dark(fake_scene, area, band="B03", direct_flat_map=False)
    assert is_dark is False
    fake_scene.resample.assert_not_called()

