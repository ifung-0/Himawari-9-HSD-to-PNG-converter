"""Additional operational AHI RGB weather composites (lazy xarray/Dask).

Recipes follow official NOAA/JMA/EUMETSAT Quick Guides:
  * **Day Cloud Phase Distinction RGB** (B13, B03, B05)
      - Red:   B13 inverted (280.65 K -> 219.65 K) — cold ice tops bright
      - Green: B03 visible reflectance (0% -> 78%) — thick clouds bright
      - Blue:  B05 1.6 um snow/ice reflectance (1% -> 59%) — liquid water bright,
               ice absorbs strongly (appears dark blue -> cyan/green contrast)
  * **Volcanic Ash RGB** (B15, B14, B13, B11)
      - Red:   B15 - B13 (-4 K -> +2 K) — silicate volcanic ash bright red/magenta
      - Green: B14 - B11 (-4 K -> +5 K) — SO2 gas bright green
      - Blue:  B13 (243 K -> 303 K)     — warm surface blue, cold cloud dark
"""

from __future__ import annotations

import numpy as np
import xarray as xr

EXTRA_COMPOSITE_BANDS: dict[str, tuple[str, ...]] = {
    "Day Cloud Phase Distinction RGB": ("B03", "B05", "B13"),
    "Volcanic Ash RGB": ("B11", "B13", "B14", "B15"),
}

EXTRA_CUSTOM_DATASET_NAMES: dict[str, str] = {
    "Day Cloud Phase Distinction RGB": "day_cloud_phase_distinction_rgb",
    "Volcanic Ash RGB": "volcanic_ash_rgb",
}

EXTRA_DAY_ONLY_PRODUCTS: frozenset[str] = frozenset({"Day Cloud Phase Distinction RGB"})


def _normalize_band(data: xr.DataArray, low: float, high: float, gamma: float = 1.0) -> xr.DataArray:
    span = max(1e-6, float(high - low))
    norm = ((data.astype(np.float32) - np.float32(low)) / np.float32(span)).clip(0.0, 1.0)
    if gamma != 1.0:
        norm = norm ** np.float32(1.0 / gamma)
    return norm


def create_day_cloud_phase_rgb(
    b03: xr.DataArray,
    b05: xr.DataArray,
    b13: xr.DataArray,
) -> xr.DataArray:
    """Build lazy Day Cloud Phase Distinction RGB ``uint8`` DataArray."""
    # Invert B13 so cold ice cloud tops (-53.5 C / 219.65 K) map to 1.0
    red = (np.float32(1.0) - _normalize_band(b13, 219.65, 280.65)).clip(0.0, 1.0)
    green = _normalize_band(b03, 0.0, 78.0)
    blue = _normalize_band(b05, 1.0, 59.0)

    rgb = xr.concat([red, green, blue], dim="bands").assign_coords(bands=["R", "G", "B"])
    rgb = (rgb.fillna(0.0).clip(0.0, 1.0) * np.float32(255.0)).round().astype(np.uint8)
    attrs = b03.attrs.copy()
    attrs["mode"] = "RGB"
    attrs["name"] = "day_cloud_phase_distinction_rgb"
    attrs["standard_name"] = "day_cloud_phase_distinction_rgb"
    rgb.attrs = attrs
    return rgb


def create_volcanic_ash_rgb(
    b11: xr.DataArray,
    b13: xr.DataArray,
    b14: xr.DataArray,
    b15: xr.DataArray,
) -> xr.DataArray:
    """Build lazy EUMETSAT/JMA Volcanic Ash RGB ``uint8`` DataArray."""
    b11_f = b11.astype(np.float32)
    b13_f = b13.astype(np.float32)
    b14_f = b14.astype(np.float32)
    b15_f = b15.astype(np.float32)

    red = _normalize_band(b15_f - b13_f, -4.0, 2.0, gamma=1.0)
    green = _normalize_band(b14_f - b11_f, -4.0, 5.0, gamma=1.0)
    blue = _normalize_band(b13_f, 243.0, 303.0, gamma=1.0)

    rgb = xr.concat([red, green, blue], dim="bands").assign_coords(bands=["R", "G", "B"])
    rgb = (rgb.fillna(0.0).clip(0.0, 1.0) * np.float32(255.0)).round().astype(np.uint8)
    attrs = b13.attrs.copy()
    attrs["mode"] = "RGB"
    attrs["name"] = "volcanic_ash_rgb"
    attrs["standard_name"] = "volcanic_ash_rgb"
    rgb.attrs = attrs
    return rgb
