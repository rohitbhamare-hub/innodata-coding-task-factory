# Coding Task: FEAT-001 — Close-match suggestions for invalid Choice values

## Repository & Baseline
- **Repository**: `pallets/click`
- **Version**: `8.5.1`
- **Baseline Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Estimated Difficulty**: `medium`

## Target Files & Symbols
Files to inspect/modify:
- `src/click/types.py`

Relevant symbols:
- `click.types.ChoiceInfoDict`
- `click.types.Choice.__init__`
- `click.types.Choice.get_invalid_choice_message`
- `click.types.Choice.to_info_dict`
- `click.types.Choice.normalize_choice`
- `click.types.Choice._normalized_mapping`
- `click.exceptions._format_possibilities`

## Frozen API & Design Decisions
- **api_signature**: `Choice(choices, case_sensitive=True, suggest_on_error=False)`
- **lazy_difflib_import**: `True`
- **match_against**: `normalized_mapping_keys_mapped_back_to_original_display_values`
- **formatter_helper**: `click.exceptions._format_possibilities`
- **to_info_dict_policy**: `include_suggest_on_error_only_when_true`

## Requirements & Acceptance Criteria
### REQ-001-1: Add suggest_on_error: bool = False parameter to Choice.__init__.
- Choice(choices) defaults self.suggest_on_error to False.
- Choice(choices, suggest_on_error=True) sets self.suggest_on_error to True.

### REQ-001-2: Preserve exact original error messages when disabled or when no close matches exist.
- With suggest_on_error=False, get_invalid_choice_message returns baseline singular/plural text without hints.
- With suggest_on_error=True and no close matches (or empty choices), get_invalid_choice_message returns baseline text with no trailing space.

### REQ-001-3: Compute close matches in Choice.get_invalid_choice_message against normalized keys and format original display values.
- Normalize invalid input via normalize_choice(value, ctx).
- Compare normalized input against normalized keys of the choice mapping.
- Map matched normalized keys back to original choice display values before formatting.
- Append _format_possibilities(display_matches) separated by a single space.

### REQ-001-4: Preserve case sensitivity, Enum choices, custom choice objects, and ctx.token_normalize_func.
- case_sensitive=False matches case-insensitively and displays original choice casing.
- Enum choices use choice.name for display; custom objects use str(choice).
- ctx.token_normalize_func is applied during matching.

### REQ-001-5: Include suggest_on_error in to_info_dict() only when True and preserve default metadata.
- Choice(('a', 'b')).to_info_dict() omits 'suggest_on_error'.
- Choice(('a', 'b'), suggest_on_error=True).to_info_dict() includes 'suggest_on_error': True.

### REQ-001-6: Lazily import difflib inside get_invalid_choice_message() to preserve lightweight Click imports.
- Importing click does not load difflib into sys.modules.
- difflib is imported only when get_invalid_choice_message runs with suggest_on_error=True.

## Backward-Compatibility Constraints
- Preserve exact baseline error messages when suggest_on_error=False or no close matches exist.
- Preserve default to_info_dict() output when suggest_on_error=False.
- Do not import difflib at module top level (tests/test_imports.py::test_light_imports).
- Emit zero warnings under filterwarnings=['error'].

## Non-Goals
- Do not enable suggest_on_error by default.
- Do not modify Choice.shell_complete, Choice.get_metavar, or Choice.get_missing_message.

## Verification
Run the Click pytest suite from the repository root with `PYTHONPATH=src` and ensure all existing tests pass with zero warnings.
