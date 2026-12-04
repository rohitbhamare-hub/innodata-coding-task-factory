# Coding Task: FEAT-002 — Native command alias support on Group

## Repository & Baseline
- **Repository**: `pallets/click`
- **Version**: `8.5.1`
- **Baseline Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Estimated Difficulty**: `medium`

## Target Files & Symbols
Files to inspect/modify:
- `src/click/core.py`

Relevant symbols:
- `click.core.Group.__init__`
- `click.core.Group.add_command`
- `click.core.Group.command`
- `click.core.Group.group`
- `click.core.Group.get_command`
- `click.core.Group.list_commands`
- `click.core.Group.format_commands`
- `click.core.Group.resolve_command`
- `click.core.Group.shell_complete`
- `click.core.Group.to_info_dict`
- `click.core._complete_visible_commands`

## Frozen API & Design Decisions
- **api_signature**: `Group.add_command(cmd, name=None, aliases=None)`
- **storage**: `Group._aliases dict mapping alias -> canonical_name`
- **resolve_command_returns**: `canonical_name`
- **help_display_format**: `canonical (alias1, alias2)`
- **collision_policy**: `atomic_prevalidation_raise_ValueError`
- **to_info_dict_policy**: `canonical_only`

## Requirements & Acceptance Criteria
### REQ-002-1: Initialize Group._aliases and keep Group.commands and list_commands() canonical-only.
- Group.__init__ initializes self._aliases as an empty dict[str, str].
- Registering aliases never inserts alias keys into self.commands or list_commands().

### REQ-002-2: Support aliases on Group.add_command with atomic collision, duplicate canonical, self-alias, duplicate alias, and empty-alias rejection.
- Group.add_command(cmd, name=None, aliases=None) stores validated aliases in self._aliases[alias] = name.
- Rejects duplicate canonical name already in self.commands or self._aliases with ValueError.
- Rejects any alias colliding with self.commands, self._aliases, canonical name, duplicates in aliases, or empty/whitespace aliases with ValueError.
- Validates all names before mutating self.commands or self._aliases so failed calls leave group state unchanged.

### REQ-002-3: Support aliases in Group.command() and Group.group() decorators while preserving no-parens usage.
- @grp.command(aliases=[...]) and @grp.group(aliases=[...]) register aliases without passing aliases to Command.__init__.
- @grp.command and @grp.group without parentheses continue to work.

### REQ-002-4: Resolve and invoke aliases via get_command() and invoke() across regular, nested, and chained groups.
- Group.get_command(ctx, alias) returns the Command mapped from self._aliases[alias].
- Invoking via alias works for single commands, nested subgroups, and chain=True groups.

### REQ-002-5: Return canonical name in resolve_command(), support token normalization, and suggest aliases on NoSuchCommand.
- Group.resolve_command returns the canonical command name so ctx.invoked_subcommand and sub_ctx.info_name are canonical.
- Token normalization (ctx.token_normalize_func) resolves normalized aliases.
- NoSuchCommand possibilities include both canonical commands and registered aliases.

### REQ-002-6: Display aliases beside canonical names in Group.format_commands() and exclude hidden commands.
- Visible commands with aliases render as 'canonical (alias1, alias2)' in help output.
- Column-width limit accounts for full formatted label including aliases.
- Commands without aliases render unchanged; hidden commands are omitted.

### REQ-002-7: Include non-hidden aliases in shell completion and keep to_info_dict() canonical-only.
- Group.shell_complete returns CompletionItems for matching non-hidden aliases and canonical commands.
- Hidden commands' aliases are excluded from shell completion.
- Group.to_info_dict(ctx)['commands'] contains canonical names only.

## Backward-Compatibility Constraints
- Group.commands and list_commands() must contain canonical names only.
- Failed add_command validation must never partially mutate Group.commands or Group._aliases.
- Preserve no-parentheses @grp.command and @grp.group decorator support.
- Exclude hidden commands from help and shell completion.
- Emit zero warnings under filterwarnings=['error'].

## Non-Goals
- Do not add an aliases parameter to top-level click.Command or @click.command.
- Do not expose _aliases in Group.to_info_dict().

## Verification
Run the Click pytest suite from the repository root with `PYTHONPATH=src` and ensure all existing tests pass with zero warnings.
