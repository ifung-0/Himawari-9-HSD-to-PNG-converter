# Implementation Plan

## Overview
Full-codebase audit and polish of the Himawari-9 HSD-to-PNG converter, verifying the recently-completed flat-map quality/budget/bilinear subsystem end-to-end, fixing residual bugs and dead code, re-auditing docs, and getting the test suite into a known-good state.

This is the follow-on to `HANDOFF.md`. The heavy lifting (TUI polish, engine flat-map subsystem completion, 10/10 `test_flat_budget.py`) is already done and verified. What remains is a systematic sweep: verify every front-end's wiring to the new engine APIs, remove dead code, re-audit documentation, commit the work, and make the test suite reliably runnable.

## Types
No new type system; Python project already using typed `@dataclass`es.

- `ProcessorConfig` already has `output_quality: str = "Standard"`,
  `max_flat_map_pixels: int = 0`, `flat_map_interpolation: str = "bilinear"`.
- Engine constants to keep consistent: `OUTPUT_QUALITY_LEVELS`,
  `CUSTOM_QUALITY_LABEL`, `FLAT_MAP_INTERPOLATION`, `FLAT_MAP_BUDGET_TIERS`,
  `FLAT_MAP_BUDGET_MAX`, `MAX_FLAT_MAP_PIXELS`.
- TUI color constants: `_CP_ACCENT` is unused — use or remove.

## Files
- `himawari_lowram_processor.py`: remove/wire up dead `_format_resolution_deg`.
- `himawari_cli.py`: apply bug-pass items (dead code, unused imports, verify
  print_config); already verified correct on the new API calls.
- `himawari_lowram_simple.py`: verify/fix new-field wiring, clean diff-artifacts.
- `himawari_tui.py`: use or remove `_CP_ACCENT`.
- `README.md` / `Details.md`: re-audit "Flat-map resolution & quality" sections.
- Tests: see Testing.

## Functions
- `_format_resolution_deg` (engine): zero call sites — remove or add a caller.
- `print_config` (cli): verify new fields print without error.
- `_read_config` / `_build_advanced_tab` (simple-gui): verify
  max_flat_map_pixels / flat_map_interpolation read+save.

## Classes
- `HimawariProcessorApp`: verify `_read_config` keeps new fields.
- `HimawariSimpleApp`: verify lazily-created vars don't crash and persist.
- `TuiState`: already carries values dict; no change expected.

## Dependencies
No new packages. Use the installed scientific stack for the lightweight subset.

## Testing
- Confirm green: `test_flat_budget` (10/10), `test_cli`,
  `test_check_environment`, `test_install_requirements`.
- Heavy render tests (`test_processor`, `test_true_color_quality`,
  `test_new_features`) are environment-bound; mark `@pytest.mark.skipif` or
  document expectations.

Commands:
```
python -m py_compile himawari_lowram_processor.py himawari_lowram_simple.py himawari_cli.py himawari_tui.py
python -m pytest tests/test_flat_budget.py tests/test_cli.py tests/test_check_environment.py tests/test_install_requirements.py -q
```

## Implementation Order
1. Fix engine dead code (`_format_resolution_deg`): remove or give a call site.
2. TUI: use or remove `_CP_ACCENT`.
3. simple-GUI: verify/fix new-field wiring + clean diff-artifacts.
4. CLI: apply the bug-pass items; re-verify `print_config`.
5. Re-audit `README.md` / `Details.md` to match the real API.
6. Run the lightweight test subset to green; mark heavy tests with skipif.
7. `git add` + commit the whole session's work (branch `test-4`).
