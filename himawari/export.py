"""Export helpers: JPEG / WebP conversion, aspect/resolution presets, and wallpaper."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

EXPORT_ASPECT_PRESETS: dict[str, tuple[int, int] | None] = {
    "None (map bounds)": None,
    "16:9 4K Wallpaper (3840x2160)": (3840, 2160),
    "16:9 Full HD (1920x1080)": (1920, 1080),
    "1:1 Square (2048x2048)": (2048, 2048),
    "9:16 Vertical (1080x1920)": (1080, 1920),
}

EXPORT_ASPECT_ORDER: tuple[str, ...] = tuple(EXPORT_ASPECT_PRESETS.keys())
SUPPORTED_RASTER_FORMATS: tuple[str, ...] = ("png", "tif", "jpg", "webp")


def normalized_export_aspect_preset(value: object) -> str:
    raw = str(value or "").strip()
    if raw in EXPORT_ASPECT_PRESETS:
        return raw
    lower = raw.lower()
    for name in EXPORT_ASPECT_ORDER:
        if lower == name.lower() or (lower and lower in name.lower()):
            return name
    return EXPORT_ASPECT_ORDER[0]


def fit_image_to_aspect_preset(image, preset: str):
    """Center-crop and resize ``image`` cleanly to ``preset`` dimensions if active."""
    from PIL import Image

    resolved = normalized_export_aspect_preset(preset)
    target = EXPORT_ASPECT_PRESETS.get(resolved)
    if target is None:
        return image
    target_w, target_h = target
    src_w, src_h = image.size
    if src_w <= 0 or src_h <= 0:
        return image
    target_ratio = target_w / float(target_h)
    src_ratio = src_w / float(src_h)

    if abs(src_ratio - target_ratio) > 1e-4:
        if src_ratio > target_ratio:
            new_w = max(1, int(round(src_h * target_ratio)))
            left = (src_w - new_w) // 2
            cropped = image.crop((left, 0, left + new_w, src_h))
        else:
            new_h = max(1, int(round(src_w / target_ratio)))
            top = (src_h - new_h) // 2
            cropped = image.crop((0, top, src_w, top + new_h))
    else:
        cropped = image

    try:
        if cropped.size == (target_w, target_h):
            return cropped if cropped is not image else image.copy()
        return cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)
    finally:
        if cropped is not image:
            cropped.close()


def finalize_raster_export(
    source_path: Path,
    target_format: str,
    quality: int = 92,
    aspect_preset: str = "None (map bounds)",
    remove_source: bool = True,
) -> Path:
    """Apply optional aspect-preset sizing and/or convert PNG to JPG or WebP.

    Always leaves GeoTIFF outputs untouched so georeferencing is preserved.
    """
    from PIL import Image

    fmt = str(target_format or "png").strip().lower()
    if fmt == "jpeg":
        fmt = "jpg"
    if fmt in {"tif", "tiff", "geotiff"} or source_path.suffix.lower() in {".tif", ".tiff"}:
        return source_path

    preset = normalized_export_aspect_preset(aspect_preset)
    needs_resize = EXPORT_ASPECT_PRESETS.get(preset) is not None
    needs_convert = fmt in {"jpg", "webp"} and source_path.suffix.lower() != f".{fmt}"
    if not needs_resize and not needs_convert:
        return source_path

    clamped_q = max(50, min(100, int(quality)))
    dest_path = source_path.with_suffix(f".{fmt}") if needs_convert else source_path
    tmp_path = dest_path.with_name(f".{dest_path.name}.{os.getpid()}.export.tmp")
    try:
        with Image.open(source_path) as opened:
            fitted = fit_image_to_aspect_preset(opened, preset)
            try:
                if fmt == "jpg":
                    rgb = fitted.convert("RGB")
                    try:
                        rgb.save(tmp_path, format="JPEG", quality=clamped_q, optimize=True)
                    finally:
                        rgb.close()
                elif fmt == "webp":
                    out_img = fitted.convert("RGB") if fitted.mode not in {"RGB", "RGBA"} else fitted
                    try:
                        out_img.save(tmp_path, format="WEBP", quality=clamped_q, method=4)
                    finally:
                        if out_img is not fitted:
                            out_img.close()
                else:
                    fitted.save(tmp_path, format="PNG")
            finally:
                if fitted is not opened:
                    fitted.close()
        tmp_path.replace(dest_path)
        if remove_source and dest_path != source_path:
            try:
                source_path.unlink(missing_ok=True)
            except OSError:
                pass
        return dest_path
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def set_desktop_wallpaper(image_path: Path) -> tuple[bool, str]:
    """Set ``image_path`` as the desktop wallpaper (Windows / macOS / GNOME)."""
    resolved = Path(image_path).expanduser().resolve()
    if not resolved.is_file():
        return False, f"Wallpaper file does not exist: {resolved}"

    if sys.platform == "win32":
        try:
            import ctypes

            SPI_SETDESKWALLPAPER = 0x0014
            SPIF_UPDATEINIFILE = 0x01
            SPIF_SENDWININICHANGE = 0x02
            ok = bool(
                ctypes.windll.user32.SystemParametersInfoW(
                    SPI_SETDESKWALLPAPER,
                    0,
                    str(resolved),
                    SPIF_UPDATEINIFILE | SPIF_SENDWININICHANGE,
                )
            )
            return (True, f"Wallpaper updated to {resolved.name}") if ok else (False, "Windows rejected wallpaper update.")
        except Exception as exc:  # noqa: BLE001
            return False, f"Could not set Windows wallpaper: {exc}"

    if sys.platform == "darwin":
        try:
            script = f'tell application "System Events" to set picture of every desktop to POSIX file "{resolved}"'
            res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
            if res.returncode == 0:
                return True, f"Wallpaper updated to {resolved.name}"
            return False, res.stderr.strip() or "osascript failed"
        except Exception as exc:  # noqa: BLE001
            return False, f"Could not set macOS wallpaper: {exc}"

    # Linux GNOME fallback
    try:
        uri = resolved.as_uri()
        res = subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.background", "picture-uri", uri],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return True, f"Wallpaper updated to {resolved.name}"
        return False, res.stderr.strip() or "gsettings unavailable"
    except Exception as exc:  # noqa: BLE001
        return False, f"Could not set desktop wallpaper: {exc}"
