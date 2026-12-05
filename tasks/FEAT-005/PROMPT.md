# Coding Task: FEAT-005 — Configurable command ordering and JSON help export in HelpFormatter

## Repository & Baseline
- **Repository**: `pallets/click`
- **Version**: `8.5.1`
- **Baseline Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Estimated Difficulty**: `medium`

## Target Files & Symbols
Files to inspect/modify:
- `src/click/formatting.py`
- `src/click/core.py`

Relevant symbols:
- `click.formatting.HelpFormatter.__init__`
- `click.formatting.HelpFormatter.write_usage`
- `click.formatting.HelpFormatter.write_heading`
- `click.formatting.HelpFormatter.write_text`
- `click.formatting.HelpFormatter.write_dl`
- `click.formatting.HelpFormatter.section`
- `click.formatting.HelpFormatter.getvalue`
- `click.formatting.HelpFormatter.to_dict`
- `click.formatting.HelpFormatter.format_json`
- `click.core.Command.format_help`
- `click.core.Command.get_help`

## Frozen API & Design Decisions
- **api_methods**: `['HelpFormatter.to_dict()', 'HelpFormatter.format_json(indent=2)']`
- **ordering_option**: `optional_sort_or_order_preserving_default`
- **lazy_json_import**: `True`
- **text_compatibility**: `preserve_exact_getvalue_output_by_default`

## Requirements & Acceptance Criteria
### REQ-005-1: Track structured help metadata (usage, text, and named sections with definition-list items) in HelpFormatter.
- HelpFormatter records usage, top-level description text, and sections created via section() / write_heading() / write_dl().
- Existing plain-text buffer and getvalue() output remain unchanged.

### REQ-005-2: Add HelpFormatter.to_dict() and HelpFormatter.format_json() for structured machine-readable help export.
- to_dict() returns a JSON-serializable dict containing usage, text, and ordered sections with their entries.
- format_json(indent=2) returns valid JSON matching to_dict().

### REQ-005-3: Support optional definition-list/command ordering while preserving insertion order by default.
- Default rendering preserves Click's existing order.
- When sorting/ordering is enabled, definition-list entries are ordered deterministically in both text and structured output.

## Backward-Compatibility Constraints
- Preserve exact baseline HelpFormatter.getvalue() and Command.get_help() plain-text output by default.
- Do not import json at module top level if test_light_imports restricts startup imports; import lazily inside format_json() if needed.
- Emit zero warnings under filterwarnings=['error'].

## Non-Goals
- Do not alter Command.to_info_dict() schema.
- Do not change default plain-text help formatting or Group alias rendering from FEAT-002.

## Verification
Run the Click pytest suite from the repository root with `PYTHONPATH=src` and ensure all existing tests pass with zero warnings.
