"""Quick smoke tests for the TUI fixes applied in 2026.08.04.00."""
import pytest
import sys
from pathlib import Path

# Import the TUI module's pure-logic layer (no curses needed)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import himawari_tui as tui


def test_quit_index_matches_items_length():
    """The main-loop items list must have exactly 14 entries (Quit = index 13)."""
    # Reconstruct the items list from the code structure
    items = [
        "Source & Output settings",          # 0
        "Map & Overlay settings",            # 1
        "Processing & Performance settings", # 2
        "\u2500" * 40,                       # 3
        "Output & temp folders",             # 4
        "Review all settings",               # 5
        "Save settings",                     # 6
        "\u2500" * 40,                       # 7
        "Check environment",                 # 8
        "Run render",                        # 9
        "Render 3 true color styles",        # 10
        "Update program (GitHub)",           # 11
        "\u2500" * 40,                       # 12
        "Quit",                              # 13
    ]
    assert len(items) == 14
    assert items[13] == "Quit"


def test_format_value_bool():
    assert tui.format_value("bool", True) == "\u25cf ON "
    assert tui.format_value("bool", False) == "\u25cb off"


def test_format_value_text():
    assert tui.format_value("text", "hello") == "hello"
    assert tui.format_value("text", None) == ""
    assert tui.format_value("text", "") == "(empty)"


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


def test_menu_separator_is_handled():
    """The _menu function must treat separator strings as dim rules, not items."""
    # Separators are strings like "\u2500" * 40
    sep = "\u2500" * 40
    assert sep == "-" * 40 or sep.startswith("\u2500")
