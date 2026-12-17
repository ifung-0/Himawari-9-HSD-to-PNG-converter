"""Tests that HimawariSimpleApp builds cleanly, preserves settings, and avoids leaks."""
from __future__ import annotations

import json
import tkinter as tk
from unittest import mock

import pytest


@pytest.fixture(scope="module")
def root():
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


def _all_read_config_var_names(root) -> tuple[object, set[str]]:
    """Return ``(app, var_names)`` for ``X_var`` attributes referenced by ``_read_config``."""
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    try:
        app._build_ui()
        code = app._read_config.__code__
        names = {name for name in code.co_names if name.endswith("_var")}
        return app, names
    finally:
        app._release_resources()


def test_simple_gui_builds_without_error(root):
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    try:
        children_first = len(root.winfo_children())
        app._build_ui()
        children_second = len(root.winfo_children())
        assert hasattr(app, "output_quality_var")
        assert children_first == children_second
    finally:
        app._release_resources()


def test_simple_gui_read_config_vars_exist(root):
    """Every self.X_var referenced by _read_config must be bound on the app."""
    app, var_names = _all_read_config_var_names(root)
    missing = {name for name in var_names if not hasattr(app, name)}
    assert not missing, f"Missing attributes on HimawariSimpleApp: {sorted(missing)}"


def test_simple_gui_output_quality_var_is_string_var(root):
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    try:
        app._build_ui()
        assert isinstance(app.output_quality_var, tk.StringVar)
        val = app.output_quality_var.get()
        assert val in (
            "Standard",
            "High",
            "Very High",
            "Ultra High",
            "Native 1 km (very large)",
            "Native 0.5 km (extreme, GeoTIFF)",
        ) or val == ""
    finally:
        app._release_resources()


def test_simple_gui_map_style_keeps_quality_combo_readonly_or_disabled(root):
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    try:
        app._map_style_var.set("disk")
        app._refresh_map_style_state()
        assert str(app.output_quality_combo.cget("state")) == "disabled"

        app._map_style_var.set("flat")
        app._refresh_map_style_state()
        assert str(app.output_quality_combo.cget("state")) == "readonly"
        assert app.map_view_var.get() == "flat"
        assert app.zoom_earth_style_var.get() is False

        app._map_style_var.set("zoom")
        app._refresh_map_style_state()
        assert app.map_view_var.get() == "flat"
        assert app.zoom_earth_style_var.get() is True
    finally:
        app._release_resources()


def test_simple_settings_auto_disables_unavailable_gpu(tmp_path, monkeypatch):
    import himawari_lowram_processor as h
    import himawari_lowram_simple as simple

    fake_settings = tmp_path / "himawari_simple_settings.json"
    fake_settings.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "config": {
                    "gpu_acceleration": True,
                    "output_quality": "Custom",
                    "flat_resolution_deg": 0.03,
                    "add_typhoon_tracks": True,
                    "typhoon_track_color": "#ff3b3b",
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(simple, "SIMPLE_SETTINGS_FILE", fake_settings)
    with mock.patch.object(
        h,
        "gpu_support_status",
        return_value=h.GpuSupportStatus(False, "CuPy not installed"),
    ):
        cfg = simple._load_simple_settings()
    assert cfg.gpu_acceleration is False
    assert cfg.output_quality in simple.SIMPLE_QUALITY_NAMES
    assert cfg.add_typhoon_tracks is True
    assert cfg.typhoon_track_color == "#ff3b3b"


def test_simple_gui_release_resources_removes_log_handler(root):
    import himawari_lowram_processor as h
    from himawari_lowram_simple import HimawariSimpleApp

    before = len(h.LOG.handlers)
    app = HimawariSimpleApp(root)
    assert len(h.LOG.handlers) == before + 1
    app._release_resources()
    assert len(h.LOG.handlers) == before
