"""Modular feature package for the Himawari-8/9 Low-RAM Imagery Processor.

Separates meteorological colormaps, operational RGB composites, HUD watermarks,
typhoon auto-crop/following, JPEG/WebP & aspect exports, temp cache management,
live watch polling, multi-job batch queues, and interactive Tkinter viewers
from the core engine facade in ``himawari_lowram_processor.py``.
"""

from __future__ import annotations

from himawari import batch, cache, colormaps, composites, export, hud, storm, viewer, watch

__all__ = [
    "batch",
    "cache",
    "colormaps",
    "composites",
    "export",
    "hud",
    "storm",
    "viewer",
    "watch",
]
