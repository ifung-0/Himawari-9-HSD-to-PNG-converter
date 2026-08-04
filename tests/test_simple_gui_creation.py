"""Smoke-test that HimawariSimpleApp builds all its Tk vars and widgets.

Catches the class of bug where _build_setup_tab references a self.X_var
that was never defined in __init__ (e.g. the output_quality_var crash of
2026-08-04).  Requires a working Tk display (headless is fine; we call
.withdraw() so no window appears).
"""
from __future__ import annotations

import tkinter as tk
import pytest


@pytest.fixture(scope="module")
def root():
    r = tk.Tk()
    r.withdraw()
    yield r
    r.destroy()


def _all_read_config_var_names(root) -> set[str]:
    """Return the set of ``X_var`` attribute names referenced by _read_config."""
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    app._build_ui()
    code = app._read_config.__code__
    names = {
        name for name in code.co_names
        if name.endswith("_var")
    }
    return app, names


def test_simple_gui_builds_without_error(root):
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    app._build_ui()
    # If _build_ui() raised no exception, the construction succeeded.
    assert hasattr(app, "output_quality_var")


def test_simple_gui_read_config_vars_exist(root):
    """Every self.X_var referenced by _read_config must be bound on the app."""
    app, var_names = _all_read_config_var_names(root)
    missing = {name for name in var_names if not hasattr(app, name)}
    assert not missing, f"Missing attributes on HimawariSimpleApp: {sorted(missing)}"


def test_simple_gui_output_quality_var_is_string_var(root):
    from himawari_lowram_simple import HimawariSimpleApp

    app = HimawariSimpleApp(root)
    app._build_ui()
    assert isinstance(app.output_quality_var, tk.StringVar)
    # Initial value must be one of the named presets or empty (never broken)
    val = app.output_quality_var.get()
    assert val in ("Standard", "High", "Very High", "Ultra High",
                   "Native 1 km (very large)", "Native 0.5 km (extreme, GeoTIFF)") or val == ""
