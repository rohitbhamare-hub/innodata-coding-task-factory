# Coding Task: FEAT-004 — Timezone-aware parsing and default tzinfo for DateTime

## Repository & Baseline
- **Repository**: `pallets/click`
- **Version**: `8.5.1`
- **Baseline Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Estimated Difficulty**: `medium`

## Target Files & Symbols
Files to inspect/modify:
- `src/click/types.py`

Relevant symbols:
- `click.types.DateTimeInfoDict`
- `click.types.DateTime.__init__`
- `click.types.DateTime._try_to_convert_date`
- `click.types.DateTime._apply_tzinfo`
- `click.types.DateTime.convert`
- `click.types.DateTime.get_metavar`
- `click.types.DateTime.to_info_dict`

## Frozen API & Design Decisions
- **api_signature**: `DateTime(formats=None, tzinfo=None, allow_iso8601=False)`
- **parse_order**: `configured_formats_before_iso8601`
- **tzinfo_policy**: `attach_to_naive_only_preserve_aware_offsets`
- **python_310_z_suffix**: `replace_trailing_Z_or_z_with_+00:00`
- **metavar_when_iso8601**: `[<formats>|ISO-8601]`
- **to_info_dict_policy**: `omit_tzinfo_completely_and_include_allow_iso8601_only_when_true`

## Requirements & Acceptance Criteria
### REQ-004-1: Add tzinfo: tzinfo | None = None and allow_iso8601: bool = False to DateTime.__init__.
- DateTime() defaults self.tzinfo to None and self.allow_iso8601 to False.
- Explicit tzinfo and allow_iso8601 values are stored and default behaviour is preserved.

### REQ-004-2: Attach configured tzinfo only to naive parsed datetimes while preserving existing offsets on aware datetimes.
- Naive parsed datetimes get dt.replace(tzinfo=self.tzinfo) when self.tzinfo is not None.
- Already-aware parsed datetimes (e.g., via %z or ISO-8601 offset) retain their original offset.

### REQ-004-3: Apply identical tzinfo attach/preserve rules to datetime instances passed directly to convert().
- Direct naive datetime returns dt.replace(tzinfo=self.tzinfo) when tzinfo is configured.
- Direct aware datetime preserves its existing offset; when tzinfo=None, direct datetime is returned unchanged.

### REQ-004-4: Try configured formats in self.formats before attempting ISO-8601 parsing.
- Configured formats in self.formats are attempted via _try_to_convert_date before datetime.fromisoformat.
- Ambiguous inputs matching a configured format use that format rather than ISO-8601.

### REQ-004-5: Support ISO-8601 fallback when allow_iso8601=True including Python 3.10-compatible trailing Z/z.
- With allow_iso8601=True, ISO-8601 strings including offsets and trailing 'Z'/'z' parse cleanly.
- Invalid strings and non-string values fail with BadParameter via self.fail().

### REQ-004-6: Update get_metavar() and error message when allow_iso8601=True while preserving originals when disabled.
- When allow_iso8601=True, get_metavar() appends '|ISO-8601' inside brackets and error text mentions ISO-8601.
- When allow_iso8601=False, get_metavar() and error text match baseline exactly.

### REQ-004-7: Omit tzinfo from to_info_dict() and include allow_iso8601 only when True.
- DateTime.to_info_dict() never includes 'tzinfo', even when self.tzinfo is set.
- Includes 'allow_iso8601': True only when self.allow_iso8601 is True; otherwise matches baseline exactly.

## Backward-Compatibility Constraints
- Preserve exact baseline parsing, metavar, error message, and to_info_dict() when tzinfo=None and allow_iso8601=False.
- Never serialize raw tzinfo objects in to_info_dict().
- Maintain Python 3.10 compatibility for trailing Z/z ISO-8601 timestamps.
- Emit zero warnings under filterwarnings=['error'].

## Non-Goals
- Do not convert aware datetimes into self.tzinfo via astimezone().
- Do not serialize tzinfo in to_info_dict().

## Verification
Run the Click pytest suite from the repository root with `PYTHONPATH=src` and ensure all existing tests pass with zero warnings.
