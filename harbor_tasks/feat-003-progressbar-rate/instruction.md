# Coding Task: FEAT-003 — Throughput rate and unit formatting in ProgressBar

## Repository & Baseline
- **Repository**: `pallets/click`
- **Version**: `8.5.1`
- **Baseline Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Estimated Difficulty**: `medium`

## Target Files & Symbols
Files to inspect/modify:
- `src/click/_termui_impl.py`
- `src/click/termui.py`

Relevant symbols:
- `click._termui_impl.ProgressBar.__init__`
- `click._termui_impl.ProgressBar.format_rate`
- `click._termui_impl.ProgressBar.format_progress_line`
- `click._termui_impl.ProgressBar.format_pos`
- `click.termui.progressbar`

## Frozen API & Design Decisions
- **api_signature**: `progressbar(..., show_rate=False, unit='it')`
- **rate_formula**: `pos / (time.time() - start)`
- **precision**: `one_decimal_place`
- **zero_or_nonpositive_elapsed**: `empty_string`
- **visible_after_completion**: `True`
- **info_bits_order**: `pos, pct, eta, rate, item_show_func`

## Requirements & Acceptance Criteria
### REQ-003-1: Add show_rate: bool = False and unit: str = 'it' to ProgressBar.__init__ and progressbar() overloads/impl.
- ProgressBar.__init__ accepts and stores self.show_rate and self.unit.
- click.termui.progressbar accepts and forwards show_rate and unit in both overloads and implementation.

### REQ-003-2: Compute cumulative throughput safely in ProgressBar.format_rate() with one decimal place.
- Returns '' without error when self.pos <= 0 or (time.time() - self.start) <= 0.
- Returns f'{rate:.1f} {self.unit}/s' (e.g., '2.5 it/s') when pos > 0 and elapsed > 0.

### REQ-003-3: Include rate in format_progress_line() before item_show_func and keep valid rate visible after completion.
- Appends format_rate() to info_bits when show_rate=True and rate string is non-empty.
- Rate appears before item_show_func output and remains rendered when finished=True if valid.
- Works for both determinate and indeterminate (length=None) progress bars and custom units.

### REQ-003-4: Preserve existing position formatting and default output when show_rate=False.
- format_pos() output is unchanged regardless of unit.
- With show_rate=False, format_progress_line() output matches baseline byte-for-byte.

## Backward-Compatibility Constraints
- Update both @t.overload signatures and concrete implementation of click.termui.progressbar.
- Preserve exact format_pos() and default format_progress_line() output when show_rate=False.
- Avoid ZeroDivisionError when pos <= 0 or elapsed <= 0.
- Emit zero warnings under filterwarnings=['error'].

## Non-Goals
- Do not replace cumulative throughput with sliding-window rate.
- Do not auto-scale units or modify format_pos().

## Verification
Run the Click pytest suite from the repository root with `PYTHONPATH=src` and ensure all existing tests pass with zero warnings.
