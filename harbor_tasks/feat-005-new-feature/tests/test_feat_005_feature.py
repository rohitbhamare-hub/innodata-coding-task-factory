import json

import click
from click.formatting import HelpFormatter


def test_help_formatter_tracks_structured_usage_text_and_sections():
    """[REQ-005-1] Track usage, description text, named sections and definition-list entries."""

    formatter = HelpFormatter(width=80)

    formatter.write_usage("tool", "--help")
    formatter.write_text("A sample command.")
    with formatter.section("Options"):
        formatter.write_dl([("--name", "Your name"), ("--count", "Number of items")])

    data = formatter.to_dict()

    assert isinstance(data, dict)
    assert data["usage"]
    assert data["text"]
    assert isinstance(data["sections"], list)
    assert any(section["name"] == "Options" for section in data["sections"])

    options = next(section for section in data["sections"] if section["name"] == "Options")
    assert options["entries"]
    assert formatter.getvalue()
    assert "Options:" in formatter.getvalue()


def test_help_formatter_exports_valid_json():
    """[REQ-005-2] Export structured help as JSON matching to_dict()."""

    formatter = HelpFormatter(width=80)

    formatter.write_usage("tool", "--help")
    formatter.write_text("A sample command.")
    with formatter.section("Options"):
        formatter.write_dl([("--name", "Your name")])

    data = formatter.to_dict()
    exported = formatter.format_json()

    parsed = json.loads(exported)

    assert parsed == data
    assert isinstance(parsed, dict)
    assert "usage" in parsed
    assert "text" in parsed
    assert "sections" in parsed


def test_help_formatter_optional_definition_list_sorting_and_command_help():
    """[REQ-005-3] Preserve insertion order by default and support optional deterministic sorting."""

    formatter = HelpFormatter(width=80)
    formatter.write_dl([("zebra", "Last"), ("apple", "First")])

    default_output = formatter.getvalue()
    assert default_output.index("zebra") < default_output.index("apple")

    sorted_formatter = HelpFormatter(width=80, sort_dl=True)
    sorted_formatter.write_dl([("zebra", "Last"), ("apple", "First")])

    sorted_output = sorted_formatter.getvalue()
    assert sorted_output.index("apple") < sorted_output.index("zebra")

    command = click.Command(
        "sample",
        params=[
            click.Option(["--zebra"], help="Last option"),
            click.Option(["--apple"], help="First option"),
        ],
    )
    default_help = command.get_help(click.Context(command))

    assert "Usage:" in default_help
    assert "Options:" in default_help
    sorted_help = command.get_help(click.Context(command), sort_dl=True)

    assert sorted_help.index("--apple") < sorted_help.index("--zebra")