#!/usr/bin/env python3
"""Smoke-test every entry point by importing + instantiating (no display).

Catches runtime AttributeError/ImportError before they reach users.
Run via: python scripts/smoke_entry_points.py  (exit 1 on any failure)
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
sys.path.insert(0, str(PROJECT))

errors: list[str] = []


def section(title: str) -> None:
    print(f"\n--- {title} ---")


def ok(label: str) -> None:
    print(f"  OK  {label}")


def fail(label: str, detail: str) -> None:
    errors.append(f"{label}: {detail}")
    print(f"  FAIL {label}: {detail}")


# ------------------------------------------------------------------
# 1. Full GUI: import, instantiate, _build_ui, check _read_config vars
# ------------------------------------------------------------------
section("Full GUI (HimawariProcessorApp)")
try:
    import tkinter as tk

    # Guard for headless machines — _build_ui needs Tk but not mainloop.
    root = tk.Tk()
    root.withdraw()

    # Import fresh from the actual file path
    spec = importlib.util.spec_from_file_location(
        "himawari_lowram_processor",
        str(PROJECT / "himawari_lowram_processor.py"),
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["himawari_lowram_processor"] = mod
    spec.loader.exec_module(mod)

    app = mod.HimawariProcessorApp(root)
    app._build_ui()

    # Verify every self.<name> that _read_config references is bound
    read_code = app._read_config.__code__
    missing = []
    for var_name in read_code.co_names:
        if var_name.startswith("self.") and not hasattr(app, var_name):
            missing.append(var_name)
    # Also check the raw variable names (without self. prefix) for the pattern
    # self.X_var.get() where X_var is a local set from self.X_var
    for var_name in read_code.co_names:
        if var_name.endswith("_var") and not hasattr(app, var_name):
            missing.append(f"self.{var_name}")
    if missing:
        fail("Full GUI", f"Missing attributes: {', '.join(missing)}")
    else:
        ok("Full GUI — _build_ui + _read_config var check passed")

    root.destroy()
except Exception as exc:
    fail("Full GUI", f"{exc.__class__.__name__}: {exc}")

# ------------------------------------------------------------------
# 2. Simple GUI: same pattern
# ------------------------------------------------------------------
section("Simple GUI (HimawariSimpleApp)")
try:
    root2 = tk.Tk()
    root2.withdraw()

    spec2 = importlib.util.spec_from_file_location(
        "himawari_lowram_simple",
        str(PROJECT / "himawari_lowram_simple.py"),
    )
    mod2 = importlib.util.module_from_spec(spec2)
    sys.modules["himawari_lowram_simple"] = mod2
    spec2.loader.exec_module(mod2)

    app2 = mod2.HimawariSimpleApp(root2)
    app2._build_ui()

    # Same check
    read_code2 = app2._read_config.__code__
    missing2 = []
    for var_name in read_code2.co_names:
        if var_name.endswith("_var") and not hasattr(app2, var_name):
            missing2.append(f"self.{var_name}")
    if missing2:
        fail("Simple GUI", f"Missing attributes: {', '.join(missing2)}")
    else:
        ok("Simple GUI — _build_ui + _read_config var check passed")

    root2.destroy()
except Exception as exc:
    fail("Simple GUI", f"{exc.__class__.__name__}: {exc}")

# ------------------------------------------------------------------
# 3. CLI: argparse --help
# ------------------------------------------------------------------
section("CLI (--help)")
try:
    result = subprocess.run(
        [sys.executable, str(PROJECT / "himawari_cli.py"), "--help"],
        capture_output=True, text=True, timeout=30,
        cwd=str(PROJECT),
    )
    if result.returncode != 0:
        fail("CLI", f"exit {result.returncode}: {result.stderr[:200]}")
    elif "--quality" not in result.stdout:
        fail("CLI", "--quality flag missing from --help output")
    else:
        ok("CLI --help ran successfully")
except Exception as exc:
    fail("CLI", f"{exc.__class__.__name__}: {exc}")

# ------------------------------------------------------------------
# 4. TUI: import + build_screens + pure logic
# ------------------------------------------------------------------
section("TUI (imports + build_screens + pure logic)")
try:
    spec3 = importlib.util.spec_from_file_location(
        "himawari_tui",
        str(PROJECT / "himawari_tui.py"),
    )
    mod3 = importlib.util.module_from_spec(spec3)
    sys.modules["himawari_tui"] = mod3
    spec3.loader.exec_module(mod3)

    # Verify pure-logic helpers
    assert mod3.format_value("bool", True) == "\u25cf ON "
    assert mod3.format_value("bool", False) == "\u25cb off"
    coerce_ok, val, _ = mod3.coerce_value("int", "42", 0)
    assert coerce_ok and val == 42
    assert mod3.cycle_choice(["A", "B", "C"], "B", 1) == "C"

    # build_screens needs the real processor (MockProc can miss attributes
    # that build_screens accesses).  Import the already-loaded engine module.
    proc = sys.modules.get("himawari_lowram_processor")
    if proc is None:
        # Reload from the file path (unlikely path, but defensive).
        spec4 = importlib.util.spec_from_file_location(
            "himawari_lowram_processor",
            str(PROJECT / "himawari_lowram_processor.py"),
        )
        proc = importlib.util.module_from_spec(spec4)
        sys.modules["himawari_lowram_processor"] = proc
        spec4.loader.exec_module(proc)
    screens = mod3.build_screens(proc)
    assert len(screens) == 3, f"Expected 3 screens, got {len(screens)}"
    ok("TUI — build_screens + pure logic passed")
except Exception as exc:
    fail("TUI", f"{exc.__class__.__name__}: {exc}")

# ------------------------------------------------------------------
# Summary
# ------------------------------------------------------------------
section("Summary")
if errors:
    for e in errors:
        print(f"  FAIL: {e}")
    raise SystemExit(1)
else:
    print("  All 4 entry points passed smoke checks.")
    raise SystemExit(0)
