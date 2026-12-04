"""Feature tests for FEAT-004: Timezone-aware parsing and default tzinfo for DateTime."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import click


def test_datetime_default_behaviour_and_metadata_preserved(runner) -> None:
    """[REQ-004-1] [REQ-004-6] [REQ-004-7] Defaults preserve naive parsing, metavar, error, and info dict."""
    dt_type = click.DateTime()
    assert dt_type.tzinfo is None
    assert dt_type.allow_iso8601 is False
    assert dt_type.to_info_dict() == {
        "param_type": "DateTime",
        "name": "datetime",
        "formats": ["%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"],
    }

    @click.command()
    @click.option("--when", type=dt_type)
    def cli(when: datetime) -> None:
        assert when.tzinfo is None
        click.echo(when.isoformat())

    ok = runner.invoke(cli, ["--when=2025-05-01T10:20:30"])
    assert ok.exit_code == 0
    assert ok.output == "2025-05-01T10:20:30\n"

    bad = runner.invoke(cli, ["--when=2025-05"])
    assert bad.exit_code == 2
    assert (
        "Invalid value for '--when': '2025-05' does not match the formats "
        "'%Y-%m-%d', '%Y-%m-%dT%H:%M:%S', '%Y-%m-%d %H:%M:%S'."
    ) in bad.output
    assert "ISO-8601" not in bad.output

    help_res = runner.invoke(cli, ["--help"])
    assert "--when [%Y-%m-%d|%Y-%m-%dT%H:%M:%S|%Y-%m-%d %H:%M:%S]" in help_res.output
    assert "ISO-8601" not in help_res.output


def test_datetime_default_tzinfo_attached_to_naive_parsed_value(runner) -> None:
    """[REQ-004-1] [REQ-004-2] Configured tzinfo is attached to naive parsed datetimes."""
    ist = timezone(timedelta(hours=5, minutes=30))
    dt_type = click.DateTime(tzinfo=ist)
    assert dt_type.tzinfo is ist

    @click.command()
    @click.option("--when", type=dt_type)
    def cli(when: datetime) -> None:
        click.echo(when.isoformat())

    res = runner.invoke(cli, ["--when=2025-05-01 08:00:00"])
    assert res.exit_code == 0
    assert res.output == "2025-05-01T08:00:00+05:30\n"


def test_datetime_preserves_existing_offset_on_aware_value() -> None:
    """[REQ-004-2] Already-aware parsed datetimes preserve their existing offset even when tzinfo is set."""
    default_tz = timezone.utc
    dt_type = click.DateTime(
        formats=["%Y-%m-%dT%H:%M:%S%z"],
        tzinfo=default_tz,
        allow_iso8601=True,
    )
    parsed_fmt = dt_type.convert("2025-05-01T08:00:00+02:00", None, None)
    assert parsed_fmt.utcoffset() == timedelta(hours=2)

    dt_iso = click.DateTime(formats=["%Y-%m-%d"], tzinfo=default_tz, allow_iso8601=True)
    parsed_iso = dt_iso.convert("2025-05-01T08:00:00-04:00", None, None)
    assert parsed_iso.utcoffset() == timedelta(hours=-4)


def test_datetime_direct_datetime_input_naive_and_aware() -> None:
    """[REQ-004-3] Direct datetime instances follow attach-naive / preserve-aware rules."""
    ist = timezone(timedelta(hours=5, minutes=30))
    dt_with_tz = click.DateTime(tzinfo=ist)

    naive = datetime(2025, 1, 15, 12, 0, 0)
    converted_naive = dt_with_tz.convert(naive, None, None)
    assert converted_naive.tzinfo == ist

    aware = datetime(2025, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    converted_aware = dt_with_tz.convert(aware, None, None)
    assert converted_aware.tzinfo == timezone.utc

    dt_default = click.DateTime()
    assert dt_default.convert(naive, None, None) is naive
    assert dt_default.convert(aware, None, None) is aware


def test_datetime_configured_formats_tried_before_iso8601() -> None:
    """[REQ-004-4] Configured formats are attempted before ISO-8601 fallback."""
    # '%Y-%d-%m' parses '2025-02-01' as Jan 2, whereas ISO-8601 parses it as Feb 1.
    dt_type = click.DateTime(formats=["%Y-%d-%m"], allow_iso8601=True)
    parsed = dt_type.convert("2025-02-01", None, None)
    assert parsed == datetime(2025, 1, 2)

    # Falls back to ISO-8601 when custom format does not match
    fallback = dt_type.convert("2025-03-15T14:30:00+01:00", None, None)
    assert fallback == datetime(2025, 3, 15, 14, 30, tzinfo=timezone(timedelta(hours=1)))


def test_datetime_allow_iso8601_with_trailing_z_python310_compat() -> None:
    """[REQ-004-5] allow_iso8601=True parses trailing Z/z as UTC and rejects invalid values."""
    est = timezone(timedelta(hours=-5))
    dt_type = click.DateTime(tzinfo=est, allow_iso8601=True)

    upper_z = dt_type.convert("2025-06-01T12:30:00Z", None, None)
    assert upper_z == datetime(2025, 6, 1, 12, 30, tzinfo=timezone.utc)

    lower_z = dt_type.convert("2025-06-01T12:30:00z", None, None)
    assert lower_z == datetime(2025, 6, 1, 12, 30, tzinfo=timezone.utc)

    with pytest.raises(click.BadParameter):
        dt_type.convert("not-a-date", None, None)

    with pytest.raises(click.BadParameter):
        dt_type.convert(12345, None, None)


def test_datetime_allow_iso8601_get_metavar_and_error_message(runner) -> None:
    """[REQ-004-6] allow_iso8601=True appends ISO-8601 to get_metavar and failure messages."""
    dt_type = click.DateTime(formats=["%Y-%m-%d"], allow_iso8601=True)

    @click.command()
    @click.option("--when", type=dt_type)
    @click.argument("extra", type=dt_type, required=False)
    def cli(when: datetime | None, extra: datetime | None) -> None:
        pass

    help_res = runner.invoke(cli, ["--help"])
    assert help_res.exit_code == 0
    assert "--when [%Y-%m-%d|ISO-8601]" in help_res.output
    assert "[%Y-%m-%d|ISO-8601]" in help_res.output
    assert "[[%Y-%m-%d|ISO-8601]]" not in help_res.output

    err_res = runner.invoke(cli, ["--when=bad-value"])
    assert err_res.exit_code == 2
    assert (
        "Invalid value for '--when': 'bad-value' does not match the format '%Y-%m-%d' or ISO-8601."
    ) in err_res.output

    multi_dt = click.DateTime(formats=["%Y-%m-%d", "%d/%m/%Y"], allow_iso8601=True)
    with pytest.raises(
        click.BadParameter,
        match=r"'bad' does not match the formats '%Y-%m-%d', '%d/%m/%Y' or ISO-8601\.",
    ):
        multi_dt.convert("bad", None, None)


def test_datetime_to_info_dict_omits_tzinfo_and_includes_allow_iso8601_only_when_true() -> None:
    """[REQ-004-7] to_info_dict omits tzinfo completely and includes allow_iso8601 only when True."""
    with_tz_only = click.DateTime(formats=["%Y-%m-%d"], tzinfo=timezone.utc)
    assert with_tz_only.to_info_dict() == {
        "param_type": "DateTime",
        "name": "datetime",
        "formats": ["%Y-%m-%d"],
    }
    assert "tzinfo" not in with_tz_only.to_info_dict()
    assert "allow_iso8601" not in with_tz_only.to_info_dict()

    with_both = click.DateTime(
        formats=["%Y-%m-%d"], tzinfo=timezone.utc, allow_iso8601=True
    )
    assert with_both.to_info_dict() == {
        "param_type": "DateTime",
        "name": "datetime",
        "formats": ["%Y-%m-%d"],
        "allow_iso8601": True,
    }
    assert "tzinfo" not in with_both.to_info_dict()
