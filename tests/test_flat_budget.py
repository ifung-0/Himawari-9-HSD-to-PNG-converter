"""Tests for the flat-map pixel budget, bilinear flat-map sampling, and the
quality presets exposed across the front-ends.

These import ``himawari_lowram_processor`` directly (no conftest alias) so they
run from the project root with a plain ``pytest``. The budget/preset tests are
pure-Python config logic; the sampler tests isolate the per-tile NumPy bilinear
math with lightweight stand-in "area" objects so they do not need a real
pyresample area or the full satellite stack.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

import himawari_lowram_processor as p


# ---------------------------------------------------------------------------
# Flat-map pixel budget tiering
# ---------------------------------------------------------------------------
def test_budget_auto_tier_low_ram():
    # <4 GiB -> 30M
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=3.9)) == 30_000_000
    # <8 GiB -> 80M
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=7.9)) == 80_000_000
    # <16 GiB -> 200M
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=15.9)) == 200_000_000
    # >=16 GiB -> 400M
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=16.0)) == 400_000_000
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=64.0)) == 400_000_000


def test_budget_explicit_cap_wins():
    cap = 123_456_789
    cfg = replace(p.default_config(), ram_limit_gb=64.0, max_flat_map_pixels=cap)
    assert p.flat_map_pixel_budget(cfg) == cap
    # Even a low-RAM machine respects a small explicit cap.
    cfg_low = replace(p.default_config(), ram_limit_gb=2.0, max_flat_map_pixels=10_000_000)
    assert p.flat_map_pixel_budget(cfg_low) == 10_000_000


def test_budget_falls_back_to_legacy_floor():
    # Invalid/zero/missing fields fall back to MAX_FLAT_MAP_PIXELS (the safe
    # legacy floor), so old behaviour is preserved.
    assert p.MAX_FLAT_MAP_PIXELS == 30_000_000
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=0.0)) == p.MAX_FLAT_MAP_PIXELS
    assert p.flat_map_pixel_budget(replace(p.default_config(), ram_limit_gb=-5.0)) == p.MAX_FLAT_MAP_PIXELS
    # A negative / non-positive cap is not a valid explicit budget, so it falls
    # through to the RAM-tiered auto budget (never zeroed and never an error).
    assert p.flat_map_pixel_budget(replace(p.default_config(), max_flat_map_pixels=-3)) >= p.MAX_FLAT_MAP_PIXELS



def test_budget_is_configurable_default():
    # New field defaults: 0 = auto (RAM-tiered) and bilinear interpolation, so a
    # freshly obtained default config keeps full backward compatibility.
    cfg = p.default_config()
    assert getattr(cfg, "max_flat_map_pixels", None) == 0
    assert getattr(cfg, "flat_map_interpolation", None) == "bilinear"
    # Explicit 0 means auto -> the budget is tiered, not zeroed.
    assert p.flat_map_pixel_budget(cfg) >= p.MAX_FLAT_MAP_PIXELS


# ---------------------------------------------------------------------------
# Quality presets (incl. the new Very High / Native 0.5 km levels)
# ---------------------------------------------------------------------------
def test_quality_levels_include_new_top_tiers():
    names = [name for name, _deg in p.OUTPUT_QUALITY_LEVELS]
    for expected in ("Very High", "Native 1 km (very large)", "Native 0.5 km (extreme, GeoTIFF)"):
        assert expected in names


def test_quality_levels_round_trip():
    for name, deg in p.OUTPUT_QUALITY_LEVELS:
        assert p.output_quality_resolution_deg(name) == deg
        assert p.output_quality_for_resolution(deg) == name


def test_quality_format_resolution_names():
    assert p._format_resolution_deg(0.005) == "0.005"
    assert p._format_resolution_deg(0.05) == "0.05"


# ---------------------------------------------------------------------------
# Bilinear / nearest per-tile sampler (isolated with stand-in areas)
# ---------------------------------------------------------------------------
def _make_areas():
    """Return (source_area, target_area) stand-ins.

    The source ``get_array_coordinates_from_lonlat(lon, lat)`` maps cols=lon and
    rows=lat, and ``flat_map_tile_lonlat`` (patched in the tests) yields exactly
    the target pixel centres as (lon=col+0.5, lat=row+0.5). This keeps the test
    focused on the interpolator logic rather than real projection math.
    """

    class _Src:
        height = 3
        width = 3

        def get_array_coordinates_from_lonlat(self, lon, lat):
            return (np.asarray(lon), np.asarray(lat))

    class _Tgt:
        height = 3
        width = 3

    return _Src(), _Tgt()


def _tile_centres_lonlat(_area, y_off, h, x_off, w):
    # Reverse-engineered to feed sample_source_band_tile: output (lon, lat)
    # grids whose projection coords are just the pixel centres (0.5, 1.5, ...).
    lat = 0.5 + y_off + np.arange(h, dtype=np.float64)[:, None]
    lon = 0.5 + x_off + np.arange(w, dtype=np.float64)[None, :]
    return np.broadcast_to(lon, (h, w)).copy(), np.broadcast_to(lat, (h, w)).copy()


def test_bilinear_renormalizes_across_nan(monkeypatch):
    # Source 3x3 with a NaN hole at (1,1).
    source = np.array(
        [
            [10.0, 20.0, 30.0],
            [40.0, np.nan, 60.0],
            [70.0, 80.0, 90.0],
        ],
        dtype=np.float32,
    )
    src_area, tgt_area = _make_areas()
    monkeypatch.setattr(p, "flat_map_tile_lonlat", _tile_centres_lonlat)

    out = p.sample_source_band_tile(
        source, src_area, tgt_area, 0, 3, 0, 3, interpolation="bilinear"
    )
    # Top-left pixel centre (0.5,0.5) mixes 10/20/40 and drops the NaN: weighted
    # sum (10+20+40)*0.25 over weight 0.75 => 23.333...
    assert out[0, 0] == pytest.approx((10 + 20 + 40) * 0.25 / 0.75)
    # A pixel whose full 2x2 stencil is all-NaN (no surviving weight) must be NaN,
    # not zero -- so it falls through to the basemap/fill instead of inventing a
    # value.
    source_allnan = np.full((3, 3), np.nan, dtype=np.float32)
    source_allnan[0, 0] = 5.0  # only (0,0) has a value; all other neighbours NaN
    out_nan = p.sample_source_band_tile(
        source_allnan, src_area, tgt_area, 0, 3, 0, 3, interpolation="bilinear"
    )
    # Pixel (1,1) centre (1.5,1.5): its four neighbours (1..2) are all NaN.
    assert np.isnan(out_nan[1, 1])



def test_nearest_takes_closest_source_sample(monkeypatch):
    # Pixel centres just below integer (x.1) so the nearest-neighbour rounding is
    # unambiguous and maps each output pixel to its own source pixel.
    centres = lambda _a, y_off, h, x_off, w: (
        np.broadcast_to(0.1 + x_off + np.arange(w, dtype=np.float64)[None, :], (h, w)).copy(),
        np.broadcast_to(0.1 + y_off + np.arange(h, dtype=np.float64)[:, None], (h, w)).copy(),
    )
    source = np.arange(9, dtype=np.float32).reshape(3, 3)
    src_area, tgt_area = _make_areas()
    monkeypatch.setattr(p, "flat_map_tile_lonlat", centres)
    out = p.sample_source_band_tile(
        source, src_area, tgt_area, 0, 3, 0, 3, interpolation="nearest"
    )
    assert out[0, 0] == pytest.approx(source[0, 0])
    assert out[1, 1] == pytest.approx(source[1, 1])
    assert out[2, 2] == pytest.approx(source[2, 2])



def test_bilinear_default_keeps_offdisk_nan(monkeypatch):
    # A target pixel whose lat/lon is not finite (off-disk) stays NaN regardless
    # of interpolation mode.
    source = np.ones((3, 3), dtype=np.float32)
    src_area, tgt_area = _make_areas()
    monkeypatch.setattr(
        p,
        "flat_map_tile_lonlat",
        lambda _a, _y, h, _x, w: (
            np.broadcast_to(np.arange(w, dtype=np.float64)[None, :], (h, w)).copy(),
            np.full((h, w), np.nan, dtype=np.float64),
        ),
    )
    out = p.sample_source_band_tile(source, src_area, tgt_area, 0, 3, 0, 3, interpolation="bilinear")
    assert np.all(np.isnan(out))


# ---------------------------------------------------------------------------
# Bilinear edge fallback (Fix #4): the +1 neighbour clamps back to the last
# valid row/col so a thin ring of valid edge pixels is not dropped to the fill
# path, which showed up as a subtle seam at the disk limb.
# ---------------------------------------------------------------------------
def test_bilinear_edge_clamps_to_last_row_col(monkeypatch):
    source = np.array(
        [
            [1.0, 2.0, 3.0],
            [4.0, 5.0, 6.0],
            [7.0, 8.0, 9.0],
        ],
        dtype=np.float32,
    )
    src_area, tgt_area = _make_areas()
    monkeypatch.setattr(p, "flat_map_tile_lonlat", _tile_centres_lonlat)
    out = p.sample_source_band_tile(source, src_area, tgt_area, 0, 3, 0, 3, interpolation="bilinear")
    # Bottom-right target centre (2.5, 2.5) needs source rows 2..3 / cols 2..3;
    # source is 3x3 so the +1 corner no longer walks off. The clamped stencil
    # is just source[2,2] == 9 (previously this pixel was dropped to NaN).
    assert out[2, 2] == pytest.approx(9.0)
    # The rest of the edge row/col must also be finite (never NaN).
    assert np.all(np.isfinite(out[-1, :]))
    assert np.all(np.isfinite(out[:, -1]))


# ---------------------------------------------------------------------------
# Budget coarsening + preset snapping (Fixes #1/#2/#3)
# ---------------------------------------------------------------------------
def test_flat_resolution_for_budget_coarsens_and_snaps():
    # A resolution/bounds combination that exceeds a small budget must coarsen
    # to a resolution that fits, and report adjusted=True.
    fitted, adjusted = p.flat_resolution_for_budget(
        -60.0, 60.0, 80.0, 200.0, 0.005, max_pixels=10_000_000
    )
    assert adjusted
    assert fitted > 0.005
    h, w = p.flat_map_shape(-60.0, 60.0, 80.0, 200.0, fitted)
    assert h * w <= 10_000_000

    # The coarsened value is a discrete preset step (0.005 grid), so it can be
    # re-labelled through output_quality_for_resolution.
    p.output_quality_for_resolution(fitted)  # must not raise


def test_flat_resolution_for_budget_unchanged_when_within_budget():
    res, adjusted = p.flat_resolution_for_budget(
        -20.0, 20.0, 100.0, 160.0, 0.1, max_pixels=100_000_000
    )
    assert not adjusted
    assert res == pytest.approx(0.1)


def test_snapped_quality_resolution_for():
    # An exact preset snaps to itself.
    assert p.snapped_quality_resolution_for(0.05) == pytest.approx(0.05)
    # A value just coarser-or-equal to a preset snaps up to that preset.
    assert p.snapped_quality_resolution_for(0.030000001) == pytest.approx(0.03)
    # Coarser than the loosest preset -> None (nothing coarser available).
    assert p.snapped_quality_resolution_for(0.2) is None
    # Non-finite junk -> None.
    assert p.snapped_quality_resolution_for(float("nan")) is None


def test_output_quality_for_resolution_tolerance():
    # Named presets round-trip and slightly-off floats still resolve (Fix #2).
    for name, deg in p.OUTPUT_QUALITY_LEVELS:
        assert p.output_quality_for_resolution(deg) == name
    assert p.output_quality_for_resolution(0.030000001) == "High"
    assert p.output_quality_for_resolution(0.0500001) == "Standard"
    # A true non-preset value reports the Custom label.
    assert p.output_quality_for_resolution(0.0432) == p.CUSTOM_QUALITY_LABEL


def test_output_quality_resolution_deg_unknown_is_none():
    assert p.output_quality_resolution_deg("Does Not Exist") is None
    assert p.output_quality_resolution_deg(p.CUSTOM_QUALITY_LABEL) is None


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))

