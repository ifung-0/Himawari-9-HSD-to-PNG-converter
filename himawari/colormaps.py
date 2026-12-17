"""Meteorological infrared & water-vapor color tables and colorbar legends.

Supports standard weather-satellite enhancement curves:
  * ``none``        — default grayscale rendering
  * ``dvorak_bd``   — classic NOAA/JMA Dvorak BD typhoon cloud-top curve
  * ``rainbow_ir``  — high-contrast Rainbow IR thermal spectrum
  * ``water_vapor`` — operational water-vapor dry-amber / moist-cyan palette
  * ``inferno``     — perceptually uniform thermal heatmap
"""

from __future__ import annotations

from functools import lru_cache
from typing import Callable

import numpy as np

IR_COLORMAPS: tuple[str, ...] = (
    "none",
    "dvorak_bd",
    "rainbow_ir",
    "water_vapor",
    "inferno",
)

IR_COLORMAP_LABELS: dict[str, str] = {
    "none": "None (Grayscale)",
    "dvorak_bd": "Dvorak BD (Typhoon IR)",
    "rainbow_ir": "Rainbow IR",
    "water_vapor": "Water Vapor (Cyan/Amber)",
    "inferno": "Inferno Thermal",
}

# Standard AHI IR / water-vapor single bands where thermal colormaps apply.
IR_ELIGIBLE_BANDS: frozenset[str] = frozenset(
    {"B07", "B08", "B09", "B10", "B11", "B12", "B13", "B14", "B15", "B16"}
)

# Brightness-temperature span represented by normalized 0..255 IR grayscale:
#   index 0   -> warm surface (+30 C / 303.15 K)
#   index 255 -> coldest overshooting cloud top (-90 C / 183.15 K)
IR_WARM_TEMP_C = 30.0
IR_COLD_TEMP_C = -90.0

# Control points as (normalized_position_0_warm_to_1_cold, (R, G, B)).
_PALETTE_STOPS: dict[str, tuple[tuple[float, tuple[int, int, int]], ...]] = {
    # Dvorak BD curve: warm gray ocean/low clouds -> crisp stepped tropical
    # cyclone rings (dark gray -31C, medium gray -41C, light gray -54C,
    # black -64C, red/crimson -70C, yellow/white -76C, magenta -82C+).
    "dvorak_bd": (
        (0.00, (18, 22, 28)),      # +30 C warm ocean/land
        (0.30, (92, 98, 108)),     # -6 C low clouds
        (0.49, (182, 188, 196)),   # -29 C mid clouds
        (0.51, (48, 86, 130)),     # -31 C DG band (deep blue-slate)
        (0.59, (64, 152, 200)),    # -41 C MG band (cyan-blue)
        (0.69, (226, 232, 240)),   # -53 C LG band (bright silver-white)
        (0.75, (28, 30, 38)),      # -60 C B band (dark charcoal ring)
        (0.81, (190, 26, 36)),     # -67 C W/CMG convective ring (crimson)
        (0.86, (245, 138, 24)),    # -73 C deep eyewall (bright orange)
        (0.91, (252, 232, 72)),    # -79 C intense top (yellow)
        (0.96, (255, 255, 255)),   # -85 C coldest top (pure white)
        (1.00, (218, 72, 238)),    # -90 C overshooting dome (magenta)
    ),
    "rainbow_ir": (
        (0.00, (12, 22, 52)),      # +30 C deep navy
        (0.22, (24, 78, 158)),     # +4 C ocean blue
        (0.42, (34, 168, 184)),    # -20 C teal
        (0.58, (72, 204, 110)),    # -40 C emerald green
        (0.70, (242, 222, 56)),    # -54 C bright yellow
        (0.81, (244, 118, 32)),    # -67 C orange
        (0.90, (216, 28, 44)),     # -78 C deep red
        (0.96, (210, 62, 220)),    # -85 C violet-magenta
        (1.00, (255, 255, 255)),   # -90 C white core
    ),
    "water_vapor": (
        (0.00, (74, 38, 14)),      # very dry descending air (dark bronze)
        (0.25, (164, 102, 36)),    # dry mid-troposphere (warm ochre)
        (0.45, (222, 186, 116)),   # dry/moist boundary (sand gold)
        (0.58, (46, 114, 168)),    # moderate moisture (steel blue)
        (0.75, (52, 186, 224)),    # high moisture plume (bright cyan)
        (0.90, (212, 240, 252)),   # cold cirrus / moist ridge (ice white)
        (1.00, (255, 255, 255)),   # deep convective tower
    ),
    "inferno": (
        (0.00, (8, 6, 20)),
        (0.22, (62, 16, 104)),
        (0.45, (148, 38, 103)),
        (0.68, (220, 88, 54)),
        (0.86, (250, 174, 32)),
        (1.00, (252, 252, 184)),
    ),
}


def normalized_ir_colormap(value: object) -> str:
    raw = str(value or "none").strip().lower().replace("-", "_").replace(" ", "_")
    if raw in IR_COLORMAPS:
        return raw
    for key, label in IR_COLORMAP_LABELS.items():
        if raw == label.lower().replace(" ", "_"):
            return key
    return "none"


def is_ir_colormap_product(product: str, single_band_labels: dict[str, str] | None = None) -> bool:
    """Return True when ``product`` is an IR / water-vapor single-band product."""
    if single_band_labels and product in single_band_labels:
        return single_band_labels[product] in IR_ELIGIBLE_BANDS
    prefix = str(product or "").strip().split(" ", 1)[0].upper()
    return prefix in IR_ELIGIBLE_BANDS


@lru_cache(maxsize=8)
def build_ir_lut(palette: str) -> np.ndarray:
    """Build a ``(256, 3)`` ``uint8`` lookup table for the named IR palette."""
    name = normalized_ir_colormap(palette)
    if name == "none" or name not in _PALETTE_STOPS:
        ramp = np.arange(256, dtype=np.uint8)
        return np.stack([ramp, ramp, ramp], axis=-1)

    stops = _PALETTE_STOPS[name]
    positions = np.asarray([pos * 255.0 for pos, _rgb in stops], dtype=np.float64)
    colors = np.asarray([rgb for _pos, rgb in stops], dtype=np.float64)
    x = np.arange(256, dtype=np.float64)
    lut = np.empty((256, 3), dtype=np.uint8)
    for ch in range(3):
        lut[:, ch] = np.clip(np.round(np.interp(x, positions, colors[:, ch])), 0, 255).astype(np.uint8)
    return lut


def colorize_ir_normalized(normalized_0_to_1: np.ndarray, palette: str) -> np.ndarray:
    """Map a 2D ``[0..1]`` array (0=warm, 1=cold) to ``(3, H, W)`` uint8 RGB."""
    lut = build_ir_lut(palette)
    finite = np.isfinite(normalized_0_to_1)
    idx = np.clip(np.round(np.where(finite, normalized_0_to_1, 0.0) * 255.0), 0, 255).astype(np.uint8)
    rgb_hwc = lut[idx]
    if not bool(finite.all()):
        rgb_hwc = rgb_hwc.copy()
        rgb_hwc[~finite] = 0
    return np.moveaxis(rgb_hwc, -1, 0)


def colorize_grayscale_image_ir(image, palette: str, valid_mask: np.ndarray | None = None):
    """Apply a meteorological IR LUT to a rendered PIL image in-place / returning RGBA.

    Uses the luminance channel (where Satpy maps cold cloud tops to brighter
    values) so single-band IR PNG/GeoTIFF images gain full Dvorak/Rainbow/WV
    colorization while preserving alpha & off-disk masks.
    """
    from PIL import Image

    name = normalized_ir_colormap(palette)
    if name == "none":
        return image
    lut = build_ir_lut(name)
    rgba = image.convert("RGBA")
    arr = np.array(rgba, dtype=np.uint8, copy=True)
    # Luminance approximates the original grayscale IR intensity cleanly.
    gray = (
        (arr[:, :, 0].astype(np.uint16) * 77
         + arr[:, :, 1].astype(np.uint16) * 150
         + arr[:, :, 2].astype(np.uint16) * 29) >> 8
    ).astype(np.uint8)
    colored = lut[gray]
    if valid_mask is not None and valid_mask.shape == gray.shape:
        mask = np.asarray(valid_mask, dtype=bool)
        arr[mask, :3] = colored[mask]
    else:
        opaque = arr[:, :, 3] > 0
        arr[opaque, :3] = colored[opaque]
    out = Image.fromarray(arr, mode="RGBA")
    if rgba is not image:
        rgba.close()
    return out


def draw_ir_colorbar_legend(
    image,
    palette: str,
    label_size: int = 14,
    font_loader: Callable[[int], object] | None = None,
) -> None:
    """Draw a sleek horizontal temperature colorbar legend in the bottom-right corner."""
    from PIL import Image, ImageDraw, ImageFont

    name = normalized_ir_colormap(palette)
    if name == "none":
        return

    width, height = image.size
    if width < 160 or height < 100:
        return

    scale = max(1.0, min(width, height) / 1400.0)
    bar_w = int(min(width * 0.34, max(200, round(320 * scale))))
    bar_h = max(12, int(round(16 * scale)))
    pad_x = max(10, int(round(14 * scale)))
    pad_y = max(8, int(round(10 * scale)))
    font_px = max(10, int(round(max(11, label_size * 0.85) * scale)))

    if font_loader is not None:
        font = font_loader(font_px)
    else:
        try:
            font = ImageFont.truetype("arial.ttf", font_px)
        except Exception:
            font = ImageFont.load_default()

    title = IR_COLORMAP_LABELS.get(name, name)
    box_w = bar_w + pad_x * 2
    box_h = pad_y * 2 + font_px + 6 + bar_h + 6 + font_px
    margin = max(12, int(round(18 * scale)))
    x0 = max(margin, width - box_w - margin)
    y0 = max(margin, height - box_h - margin)

    draw = ImageDraw.Draw(image, "RGBA")
    # Translucent dark-glass backing card
    draw.rounded_rectangle(
        (x0, y0, x0 + box_w, y0 + box_h),
        radius=max(6, int(round(8 * scale))),
        fill=(10, 15, 28, 198),
        outline=(56, 189, 248, 150),
        width=max(1, int(round(1.2 * scale))),
    )
    draw.text((x0 + pad_x, y0 + pad_y - 2), title, fill=(241, 245, 249, 245), font=font)

    # Render the 256-step LUT strip (left = cold -90 C, right = warm +30 C)
    lut = build_ir_lut(name)[::-1]  # index 0 = coldest (-90 C), 255 = warmest (+30 C)
    strip = Image.fromarray(lut[None, :, :], mode="RGB").resize((bar_w, bar_h), Image.Resampling.BILINEAR)
    bx = x0 + pad_x
    by = y0 + pad_y + font_px + 4
    image.paste(strip, (bx, by))
    strip.close()
    draw.rectangle((bx, by, bx + bar_w, by + bar_h), outline=(148, 163, 184, 180), width=1)

    # Temperature tick labels
    ticks = (
        (0.0, "-90°C"),
        (0.25, "-60°C"),
        (0.50, "-30°C"),
        (0.75, "0°C"),
        (1.0, "+30°C"),
    )
    ty = by + bar_h + 4
    for frac, text in ticks:
        tx = bx + int(round(frac * bar_w))
        anchor = "la" if frac == 0.0 else ("ra" if frac == 1.0 else "ma")
        try:
            draw.text((tx, ty), text, fill=(203, 213, 225, 235), font=font, anchor=anchor)
        except Exception:
            draw.text((max(bx, tx - 14), ty), text, fill=(203, 213, 225, 235), font=font)
