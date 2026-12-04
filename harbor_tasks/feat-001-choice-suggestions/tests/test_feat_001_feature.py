"""Feature tests for FEAT-001: Close-match suggestions for invalid Choice values."""

from __future__ import annotations

import enum
import os
import subprocess
import sys

import pytest

import click


def test_choice_suggest_on_error_default_disabled(runner) -> None:
    """[REQ-001-1] [REQ-001-2] suggest_on_error defaults to False and preserves exact baseline errors."""
    choice = click.Choice(["foo", "bar", "baz"])
    assert choice.suggest_on_error is False
    assert (
        choice.get_invalid_choice_message("fob", ctx=None)
        == "'fob' is not one of 'foo', 'bar', 'baz'."
    )

    @click.command()
    @click.option("--method", type=choice)
    def cli(method: str) -> None:
        click.echo(method)

    result = runner.invoke(cli, ["--method=fob"])
    assert result.exit_code == 2
    assert (
        "Invalid value for '--method': 'fob' is not one of 'foo', 'bar', 'baz'."
        in result.output
    )
    assert "Did you mean" not in result.output


def test_choice_suggest_on_error_single_and_multiple_matches(runner) -> None:
    """[REQ-001-3] suggest_on_error=True appends single or multiple close matches via _format_possibilities."""
    single_choice = click.Choice(["deploy", "delete", "status"], suggest_on_error=True)
    assert single_choice.suggest_on_error is True
    assert (
        single_choice.get_invalid_choice_message("deplo", ctx=None)
        == "'deplo' is not one of 'deploy', 'delete', 'status'. Did you mean 'deploy'?"
    )

    multi_choice = click.Choice(["start", "stats", "state"], suggest_on_error=True)
    msg = multi_choice.get_invalid_choice_message("stat", ctx=None)
    assert (
        msg
        == "'stat' is not one of 'start', 'stats', 'state'. (Did you mean one of: 'start', 'state', 'stats'?)"
    )

    @click.command()
    @click.option("--action", type=single_choice)
    def cli(action: str) -> None:
        click.echo(action)

    result = runner.invoke(cli, ["--action=deplo"])
    assert result.exit_code == 2
    assert "Did you mean 'deploy'?" in result.output


def test_choice_suggest_on_error_no_close_matches_and_empty_choices() -> None:
    """[REQ-001-2] No suggestions or trailing space when no close matches exist or choices is empty."""
    choice = click.Choice(["alpha", "beta"], suggest_on_error=True)
    assert (
        choice.get_invalid_choice_message("zzzzz", ctx=None)
        == "'zzzzz' is not one of 'alpha', 'beta'."
    )

    empty_choice = click.Choice([], suggest_on_error=True)
    assert empty_choice.get_invalid_choice_message("foo", ctx=None) == "'foo' is not one of ."

    single = click.Choice(["only"], suggest_on_error=True)
    assert single.get_invalid_choice_message("zzzz", ctx=None) == "'zzzz' is not 'only'."


def test_choice_suggest_on_error_case_insensitive_preserves_display_value(runner) -> None:
    """[REQ-001-4] Case-insensitive matching compares normalized keys and formats original display values."""
    choice = click.Choice(
        ["DeployProd", "CheckStatus", "BuildAll"],
        case_sensitive=False,
        suggest_on_error=True,
    )
    msg = choice.get_invalid_choice_message("deploypro", ctx=None)
    assert "Did you mean 'DeployProd'?" in msg

    @click.command()
    @click.option("--task", type=choice)
    def cli(task: str) -> None:
        click.echo(task)

    result = runner.invoke(cli, ["--task=buildal"])
    assert result.exit_code == 2
    assert "Did you mean 'BuildAll'?" in result.output


def test_choice_suggest_on_error_enum_custom_and_token_normalize(runner) -> None:
    """[REQ-001-4] Supports Enum choices, custom objects, and ctx.token_normalize_func."""

    class Color(enum.Enum):
        CRIMSON = 1
        COBALT = 2
        CANARY = 3

    enum_choice = click.Choice(Color, case_sensitive=False, suggest_on_error=True)
    assert "Did you mean 'CRIMSON'?" in enum_choice.get_invalid_choice_message("crimso", ctx=None)

    class Target:
        def __init__(self, name: str) -> None:
            self.name = name

        def __str__(self) -> str:
            return self.name

    custom_choice = click.Choice(
        [Target("Production"), Target("Staging")],
        case_sensitive=False,
        suggest_on_error=True,
    )
    assert "Did you mean 'Production'?" in custom_choice.get_invalid_choice_message(
        "producton", ctx=None
    )

    @click.command(context_settings={"token_normalize_func": lambda s: s.replace("-", "_")})
    @click.option(
        "--env",
        type=click.Choice(["prod_east", "dev_west"], suggest_on_error=True),
    )
    def cli(env: str) -> None:
        click.echo(env)

    result = runner.invoke(cli, ["--env=prod-eas"])
    assert result.exit_code == 2
    assert "Did you mean 'prod_east'?" in result.output


def test_choice_suggest_on_error_to_info_dict() -> None:
    """[REQ-001-5] to_info_dict omits suggest_on_error when False and includes it when True."""
    default_choice = click.Choice(("a", "b"))
    assert default_choice.to_info_dict() == {
        "param_type": "Choice",
        "name": "choice",
        "choices": ("a", "b"),
        "case_sensitive": True,
    }
    assert "suggest_on_error" not in default_choice.to_info_dict()

    enabled_choice = click.Choice(("a", "b"), suggest_on_error=True)
    assert enabled_choice.to_info_dict() == {
        "param_type": "Choice",
        "name": "choice",
        "choices": ("a", "b"),
        "case_sensitive": True,
        "suggest_on_error": True,
    }


def test_choice_suggest_on_error_lazy_difflib_import() -> None:
    """[REQ-001-6] difflib is imported lazily only when suggest_on_error=True formats an error."""
    script = (
        "import sys, click\n"
        "assert 'difflib' not in sys.modules\n"
        "c_off = click.Choice(['alpha', 'beta'], suggest_on_error=False)\n"
        "c_off.get_invalid_choice_message('alph', None)\n"
        "assert 'difflib' not in sys.modules\n"
        "c_on = click.Choice(['alpha', 'beta'], suggest_on_error=True)\n"
        "assert 'difflib' not in sys.modules\n"
        "msg = c_on.get_invalid_choice_message('alph', None)\n"
        "assert 'difflib' in sys.modules\n"
        "assert \"Did you mean 'alpha'?\" in msg\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
