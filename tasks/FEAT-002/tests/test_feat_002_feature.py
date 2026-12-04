"""Feature tests for FEAT-002: Native command alias support on Group."""

from __future__ import annotations

import pytest

import click
from click.shell_completion import ShellComplete


def test_group_aliases_canonical_list_commands_and_to_info_dict() -> None:
    """[REQ-002-1] [REQ-002-7] Group._aliases stores aliases separately; commands, list_commands, and to_info_dict stay canonical."""
    grp = click.Group("cli")
    assert grp._aliases == {}

    @click.command("checkout")
    def checkout() -> None:
        pass

    grp.add_command(checkout, aliases=["co", "chk"])
    assert grp._aliases == {"co": "checkout", "chk": "checkout"}
    assert list(grp.commands.keys()) == ["checkout"]

    ctx = click.Context(grp)
    assert grp.list_commands(ctx) == ["checkout"]
    info = grp.to_info_dict(ctx)
    assert list(info["commands"].keys()) == ["checkout"]
    assert "_aliases" not in info
    assert "aliases" not in info


def test_group_add_command_with_aliases_and_invocation(runner) -> None:
    """[REQ-002-2] [REQ-002-4] add_command(..., aliases=...) registers aliases and resolves via get_command/invoke."""
    grp = click.Group("cli")

    @click.command("status")
    def status_cmd() -> None:
        click.echo("status ok")

    grp.add_command(status_cmd, name="state", aliases=["st", "stat"])

    ctx = click.Context(grp)
    assert grp.get_command(ctx, "state") is status_cmd
    assert grp.get_command(ctx, "st") is status_cmd
    assert grp.get_command(ctx, "stat") is status_cmd
    assert grp.get_command(ctx, "missing") is None

    for arg in ("state", "st", "stat"):
        res = runner.invoke(grp, [arg])
        assert res.exit_code == 0
        assert res.output == "status ok\n"


def test_group_aliases_reject_collisions_atomically() -> None:
    """[REQ-002-2] Collisions raise ValueError and never partially mutate Group.commands or Group._aliases."""
    grp = click.Group("cli")
    cmd_a = click.Command("checkout")
    cmd_b = click.Command("commit")
    grp.add_command(cmd_a, aliases=["co"])

    # Alias collides with existing alias (even though first alias 'cm' is free -> must not mutate!)
    with pytest.raises(ValueError):
        grp.add_command(cmd_b, aliases=["cm", "co"])
    assert list(grp.commands.keys()) == ["checkout"]
    assert grp._aliases == {"co": "checkout"}

    # Alias collides with existing canonical command name
    with pytest.raises(ValueError):
        grp.add_command(cmd_b, aliases=["cm", "checkout"])
    assert list(grp.commands.keys()) == ["checkout"]
    assert grp._aliases == {"co": "checkout"}

    # Duplicate canonical command name rejected atomically
    with pytest.raises(ValueError):
        grp.add_command(click.Command("checkout"), aliases=["chk"])
    assert grp._aliases == {"co": "checkout"}

    # Canonical command name colliding with existing alias rejected atomically
    with pytest.raises(ValueError):
        grp.add_command(click.Command("co"), aliases=["c2"])
    assert list(grp.commands.keys()) == ["checkout"]
    assert grp._aliases == {"co": "checkout"}


def test_group_aliases_reject_self_duplicate_and_empty() -> None:
    """[REQ-002-2] Self-aliases, duplicate aliases, empty/whitespace aliases, and str aliases are rejected."""
    grp = click.Group("cli")

    with pytest.raises(ValueError):
        grp.add_command(click.Command("run"), aliases=["run"])

    with pytest.raises(ValueError):
        grp.add_command(click.Command("run"), aliases=["r", "r"])

    with pytest.raises(ValueError):
        grp.add_command(click.Command("run"), aliases=[""])

    with pytest.raises(ValueError):
        grp.add_command(click.Command("run"), aliases=["   "])

    with pytest.raises(TypeError):
        grp.add_command(click.Command("run"), aliases="r")  # type: ignore[arg-type]

    assert grp.commands == {}
    assert grp._aliases == {}


def test_group_command_and_group_decorators_with_aliases_and_no_parens(runner) -> None:
    """[REQ-002-3] Group.command() and Group.group() support aliases while preserving no-parens usage."""

    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["ls", "list"])
    def show() -> None:
        click.echo("shown")

    @cli.command
    def plain() -> None:
        click.echo("plain")

    @cli.group(aliases=["db"])
    def database() -> None:
        click.echo("db-group")

    @database.command(aliases=["mig"])
    def migrate() -> None:
        click.echo("migrated")

    @cli.group
    def subplain() -> None:
        click.echo("subplain")

    @subplain.command
    def ping() -> None:
        click.echo("pong")

    assert runner.invoke(cli, ["ls"]).output == "shown\n"
    assert runner.invoke(cli, ["plain"]).output == "plain\n"
    assert runner.invoke(cli, ["db", "mig"]).output == "db-group\nmigrated\n"
    assert runner.invoke(cli, ["subplain", "ping"]).output == "subplain\npong\n"


def test_group_aliases_nested_groups_and_chain_invocation(runner) -> None:
    """[REQ-002-4] Aliases work across nested groups and chain=True groups."""

    @click.group(chain=True)
    def cli() -> None:
        pass

    @cli.command(aliases=["b"])
    def build() -> None:
        click.echo("build")

    @cli.command(aliases=["t"])
    def test() -> None:
        click.echo("test")

    res = runner.invoke(cli, ["b", "t", "build"])
    assert res.exit_code == 0
    assert res.output.splitlines() == ["build", "test", "build"]

    @click.group()
    def root() -> None:
        pass

    @root.group(aliases=["r"])
    def remote() -> None:
        pass

    @remote.command(aliases=["a"])
    def add() -> None:
        click.echo("remote-added")

    nested_res = runner.invoke(root, ["r", "a"])
    assert nested_res.exit_code == 0
    assert nested_res.output == "remote-added\n"


def test_group_resolve_command_canonical_invoked_subcommand_and_info_name(runner) -> None:
    """[REQ-002-5] resolve_command returns canonical name so ctx.invoked_subcommand and ctx.info_name are canonical."""
    observed: dict[str, str | None] = {}

    @click.group()
    @click.pass_context
    def cli(ctx: click.Context) -> None:
        observed["invoked_subcommand"] = ctx.invoked_subcommand

    @click.command("orig")
    @click.pass_context
    def sub(ctx: click.Context) -> None:
        observed["sub_info_name"] = ctx.info_name
        click.echo(f"ran:{ctx.info_name}")

    cli.add_command(sub, name="deploy", aliases=["d", "dep"])

    res = runner.invoke(cli, ["d"])
    assert res.exit_code == 0
    assert res.output == "ran:deploy\n"
    assert observed == {"invoked_subcommand": "deploy", "sub_info_name": "deploy"}

    help_res = runner.invoke(cli, ["dep", "--help"])
    assert help_res.exit_code == 0
    assert "Usage: cli deploy [OPTIONS]" in help_res.output


def test_group_aliases_token_normalization_and_unknown_suggestions(runner) -> None:
    """[REQ-002-5] Token normalization resolves normalized aliases and NoSuchCommand suggests aliases."""

    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli() -> None:
        pass

    @cli.command(aliases=["chk", "co"])
    def checkout() -> None:
        click.echo("checked-out")

    ok = runner.invoke(cli, ["CHK"])
    assert ok.exit_code == 0
    assert ok.output == "checked-out\n"

    bad = runner.invoke(cli, ["chkk"])
    assert bad.exit_code == 2
    assert "Did you mean 'chk'?" in bad.output


def test_group_aliases_help_formatting_and_hidden_exclusion(runner) -> None:
    """[REQ-002-6] Help shows 'canonical (alias1, alias2)', adjusts width, and hides hidden commands."""

    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["co", "chk"])
    def checkout() -> None:
        """Switch branches or restore working tree files."""

    @cli.command()
    def plain() -> None:
        """Plain command."""

    @cli.command(hidden=True, aliases=["sec"])
    def secret() -> None:
        """Hidden command."""

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "checkout (co, chk)" in res.output
    assert "plain" in res.output
    assert "secret" not in res.output
    assert "sec" not in res.output


def test_group_aliases_shell_completion_and_hidden_exclusion() -> None:
    """[REQ-002-7] Shell completion includes non-hidden aliases and excludes hidden commands' aliases."""

    @click.group()
    def cli() -> None:
        pass

    @cli.command(aliases=["co", "chk"])
    def checkout() -> None:
        """Check out."""

    @cli.command(hidden=True, aliases=["chh"])
    def clandestine() -> None:
        """Hidden."""

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    all_words = [c.value for c in comp.get_completions([], "")]
    assert "checkout" in all_words
    assert "co" in all_words
    assert "chk" in all_words
    assert "clandestine" not in all_words
    assert "chh" not in all_words

    ch_words = [c.value for c in comp.get_completions([], "ch")]
    assert ch_words == ["checkout", "chk"]
