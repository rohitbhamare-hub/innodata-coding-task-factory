# Coding Task: FEAT-005 — Configurable command ordering and JSON help export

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

## Requirements & Acceptance Criteria

### REQ-005-1: Track structured help metadata.
- Track usage, top-level description text, and named sections.
- Track definition-list entries inside their corresponding sections.
- Preserve the existing plain-text buffer and `getvalue()` output.

### REQ-005-2: Export structured help as JSON.
- Implement `HelpFormatter.to_dict()`.
- Return a JSON-serializable dictionary containing usage, text, and ordered sections with entries.
- Implement `HelpFormatter.format_json(indent=2)`.
- Return valid JSON matching `to_dict()`.

### REQ-005-3: Support optional definition-list sorting.
- Preserve insertion order by default.
- Support deterministic sorting when enabled.
- Apply the selected ordering to both text rendering and structured output.
- Support the optional `sort_dl` argument through command help generation.

## Frozen Design Decisions
- API methods: `HelpFormatter.to_dict()` and `HelpFormatter.format_json(indent=2)`.
- Default ordering preserves insertion order.
- Sorting is optional.
- Import `json` lazily inside `format_json()`.

## Backward-Compatibility Constraints
- Preserve exact baseline `HelpFormatter.getvalue()` and `Command.get_help()` plain-text output by default.
- Do not import `json` at module level.
- Emit zero warnings under `filterwarnings=['error']`.
- Do not change the existing `Command.to_info_dict()` schema.
- Do not change Group alias rendering.

## Verification
Run the feature tests and relevant upstream regression tests from the repository root with `PYTHONPATH=src`.

Ensure that:
- Feature tests pass.
- Upstream regression tests pass.
- Existing plain-text help formatting remains unchanged by default.
