"""Sleek translucent timestamp & satellite HUD watermark overlay.

Burns the scan timestamp (UTC + optional local timezone offset), satellite
identifier, and product name into a resolution-scaled glass badge in any corner
of a rendered PNG, JPEG, WebP, or GeoTIFF image.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

HUD_POSITIONS: tuple[str, ...] = (
    "bottom-left",
    "bottom-right",
    "top-left",
    "top-right",
)


def normalized_hud_position(value: object) -> str:
    raw = str(value or "bottom-left").strip().lower().replace("_", "-").replace(" ", "-")
    return raw if raw in HUD_POSITIONS else "bottom-left"


def format_hud_timestamp(scan_time: datetime, tz_offset_hours: float = 0.0) -> str:
    """Format scan time as UTC plus an optional local timezone clock."""
    utc_str = scan_time.strftime("%Y-%m-%d  %H:%M UTC")
    try:
        offset = float(tz_offset_hours)
    except (TypeError, ValueError):
        offset = 0.0
    if abs(offset) < 1e-6:
        return utc_str
    local_dt = scan_time + timedelta(hours=offset)
    sign = "+" if offset >= 0 else "-"
    abs_h = abs(offset)
    if abs(abs_h - round(abs_h)) < 1e-3:
        tz_tag = f"UTC{sign}{int(round(abs_h))}"
    else:
        hours = int(abs_h)
        mins = int(round((abs_h - hours) * 60))
        tz_tag = f"UTC{sign}{hours}:{mins:02d}"
    return f"{utc_str}   \u2022   {local_dt.strftime('%H:%M')} {tz_tag}"


def satellite_display_name(sat_id: str) -> str:
    upper = str(sat_id or "").upper()
    if "H08" in upper or "HIMAWARI8" in upper or "HIMAWARI-8" in upper:
        return "Himawari-8 AHI"
    if "H09" in upper or "HIMAWARI9" in upper or "HIMAWARI-9" in upper:
        return "Himawari-9 AHI"
    return "Himawari AHI"


def draw_timestamp_hud(
    image,
    scan_time: datetime,
    product: str,
    sat_id: str = "HS_H09",
    tz_offset_hours: float = 0.0,
    position: str = "bottom-left",
    font_loader: Callable[[int], object] | None = None,
) -> None:
    """Draw a translucent midnight-glass timestamp/product badge onto ``image``."""
    from PIL import ImageDraw, ImageFont

    width, height = image.size
    if width < 180 or height < 90:
        return

    pos = normalized_hud_position(position)
    # Scale crisply across 800px previews, 3000px flat maps, and 22000px full disks.
    scale = max(0.85, min(width, height) / 1400.0)
    title_px = max(12, int(round(19 * scale)))
    sub_px = max(10, int(round(13 * scale)))

    def load_font(size: int):
        if font_loader is not None:
            return font_loader(size)
        for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "arial.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except Exception:
                continue
        return ImageFont.load_default()

    title_font = load_font(title_px)
    sub_font = load_font(sub_px)

    line1 = format_hud_timestamp(scan_time, tz_offset_hours)
    line2 = f"{satellite_display_name(sat_id)}  \u2022  {product}"

    draw = ImageDraw.Draw(image, "RGBA")
    bbox1 = draw.textbbox((0, 0), line1, font=title_font)
    bbox2 = draw.textbbox((0, 0), line2, font=sub_font)
    w1, h1 = bbox1[2] - bbox1[0], bbox1[3] - bbox1[1]
    w2, h2 = bbox2[2] - bbox2[0], bbox2[3] - bbox2[1]

    pad_x = max(12, int(round(16 * scale)))
    pad_y = max(8, int(round(11 * scale)))
    accent_w = max(3, int(round(4 * scale)))
    gap = max(4, int(round(6 * scale)))

    box_w = min(width - 20, max(w1, w2) + pad_x * 2 + accent_w + max(6, int(round(8 * scale))))
    box_h = pad_y * 2 + h1 + gap + h2
    margin = max(12, int(round(18 * scale)))

    if "right" in pos:
        x0 = max(margin, width - box_w - margin)
    else:
        x0 = margin
    if "top" in pos:
        y0 = margin
    else:
        y0 = max(margin, height - box_h - margin)

    radius = max(6, int(round(9 * scale)))
    draw.rounded_rectangle(
        (x0, y0, x0 + box_w, y0 + box_h),
        radius=radius,
        fill=(10, 15, 28, 202),
        outline=(56, 189, 248, 145),
        width=max(1, int(round(1.2 * scale))),
    )
    # Left sky-blue accent bar inside badge
    bar_pad = max(6, int(round(8 * scale)))
    draw.rounded_rectangle(
        (x0 + bar_pad, y0 + bar_pad, x0 + bar_pad + accent_w, y0 + box_h - bar_pad),
        radius=max(1, accent_w // 2),
        fill=(56, 189, 248, 245),
    )

    tx = x0 + bar_pad + accent_w + max(8, int(round(10 * scale)))
    ty1 = y0 + pad_y - bbox1[1]
    ty2 = y0 + pad_y + h1 + gap - bbox2[1]
    draw.text((tx, ty1), line1, fill=(248, 250, 252, 250), font=title_font)
    draw.text((tx, ty2), line2, fill=(148, 163, 184, 240), font=sub_font)
