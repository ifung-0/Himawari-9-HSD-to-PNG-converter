"""Unit tests for the TUI pure-logic layer, dashboard summary, navigation, and reconciliation."""
from __future__ import annotations

import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import himawari_lowram_processor as h
import himawari_tui as tui


def test_quit_index_matches_items_length():
    """The main-loop items list must have exactly 14 entries (Quit = index 13)."""
    items = list(tui.MAIN_MENU_ITEMS)
    assert len(items) == 14
    assert items[13] == "Quit"


def test_format_value_bool():
    assert tui.format_value("bool", True) == "\u25cf ON "
    assert tui.format_value("bool", False) == "\u25cb off"


def test_format_value_text():
    assert tui.format_value("text", "hello") == "hello"
    assert tui.format_value("text", None) == ""
    assert tui.format_value("text", "") == "(empty)"


def test_format_field_display_and_helpers():
    choice_f = tui.Field("mode", "Mode", "choice", ["Single Image", "Timelapse"])
    assert "\u25c2 Single Image \u25b8" == tui.format_field_display(choice_f, "Single Image")
    color_f = tui.Field("border_line_color", "Border colour", "text")
    assert tui.format_field_display(color_f, "#d8dee8").startswith("\u25a0 ")
    assert tui.truncate_middle("C:/very/long/path/to/outputs/file.png", 16).count("\u2026") == 1
    assert len(tui.truncate_middle("C:/very/long/path/to/outputs/file.png", 16)) == 16
    bar = tui.format_progress_bar(5, 10, width=10)
    assert "50%" in bar and "\u2588" * 5 in bar


def test_coerce_value_int():
    ok, val, err = tui.coerce_value("int", "42", 0)
    assert ok and val == 42 and err == ""


def test_coerce_value_int_invalid():
    ok, val, err = tui.coerce_value("int", "abc", 10)
    assert not ok and val == 10


def test_cycle_choice_wraps():
    choices = ["A", "B", "C"]
    assert tui.cycle_choice(choices, "B", 1) == "C"
    assert tui.cycle_choice(choices, "C", 1) == "A"
    assert tui.cycle_choice(choices, "A", -1) == "C"


def test_menu_separator_is_handled_and_skipped():
    """Separators must be detected and skipped during Up/Down/clamp navigation."""
    items = list(tui.MAIN_MENU_ITEMS)
    assert tui.is_menu_separator(items[3])
    assert tui.is_menu_separator(items[7])
    assert tui.is_menu_separator(items[12])
    assert not tui.is_menu_separator(items[0])

    assert tui.step_menu_index(items, 2, 1) == 4
    assert tui.step_menu_index(items, 4, -1) == 2
    assert tui.clamp_menu_index(items, 12) == 13


def test_dashboard_summary_contains_live_config_fields(tmp_path):
    state = tui.TuiState(h)
    state.output_dir = tmp_path / "outputs"
    state.temp_dir = tmp_path / "temp"
    summary = tui.build_dashboard_summary(state)
    assert summary["status_kind"] in {"ok", "warn", "err"}
    assert summary["product"] == state.values["composite_choice"]
    assert len(summary["overlays"]) == 6
    assert "RAM" in summary["perf"]


def test_reconcile_map_view_zoom_earth_and_quality():
    state = tui.TuiState(h)
    state.values["map_view"] = "native"
    state.values["zoom_earth_style"] = True
    notice = tui._reconcile_output_quality(state, "zoom_earth_style")
    assert state.values["map_view"] == "flat"
    assert "flat" in notice

    state.values["map_view"] = "native"
    tui._reconcile_output_quality(state, "map_view")
    assert state.values["zoom_earth_style"] is False

    state.values["map_view"] = "flat"
    state.values["flat_min_lat"] = 10.0
    state.values["flat_max_lat"] = 20.0
    state.values["flat_min_lon"] = 120.0
    state.values["flat_max_lon"] = 130.0
    state.values["output_quality"] = "High"
    tui._reconcile_output_quality(state, "output_quality")
    assert state.values["flat_resolution_deg"] == h.output_quality_resolution_deg("High")

    state.values["flat_resolution_deg"] = 0.037
    tui._reconcile_output_quality(state, "flat_resolution_deg")
    assert state.values["output_quality"] == h.CUSTOM_QUALITY_LABEL


def test_reconcile_gpu_unavailable_reverts_toggle():
    state = tui.TuiState(h)
    state.values["gpu_acceleration"] = True
    with mock.patch.object(
        h,
        "gpu_support_status",
        return_value=h.GpuSupportStatus(False, "CuPy missing"),
    ):
        notice = tui._reconcile_output_quality(state, "gpu_acceleration")
    assert state.values["gpu_acceleration"] is False
    assert "GPU unavailable" in notice
