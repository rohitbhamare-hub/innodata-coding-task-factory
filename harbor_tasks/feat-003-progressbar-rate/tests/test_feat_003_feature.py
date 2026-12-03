"""Feature tests for FEAT-003: Throughput rate and unit formatting in ProgressBar."""

from __future__ import annotations

import io
import time

import click
import click._termui_impl


class FakeClock:
    def __init__(self, initial: float = 1000.0) -> None:
        self.now = initial

    def advance_time(self, seconds: float = 1.0) -> None:
        self.now += seconds

    def time(self) -> float:
        return self.now


def test_progressbar_show_rate_default_false_preserves_output(monkeypatch) -> None:
    """[REQ-003-1] [REQ-003-4] Defaults are show_rate=False, unit='it', and baseline line is unchanged."""
    clock = FakeClock()
    monkeypatch.setattr(time, "time", clock.time)

    bar_default = click.progressbar(range(4), width=8)
    assert bar_default.show_rate is False
    assert bar_default.unit == "it"

    bar_direct = click._termui_impl.ProgressBar(range(4), width=8)
    assert bar_direct.show_rate is False
    assert bar_direct.unit == "it"

    with click.progressbar(range(4), width=8, show_pos=True, file=io.StringIO()) as bar:
        bar.pos = 2
        clock.advance_time(2.0)
        assert bar.format_progress_line() == "  [####----]  2/4"

    with click.progressbar(
        range(4), width=8, show_pos=True, show_percent=True, file=io.StringIO()
    ) as bar2:
        bar2.pos = 2
        clock.advance_time(2.0)
        assert bar2.format_progress_line() == "  [####----]  2/4   50%"


def test_progressbar_format_rate_fake_clock_and_one_decimal(monkeypatch) -> None:
    """[REQ-003-2] format_rate computes cumulative items/sec formatted to one decimal place."""
    clock = FakeClock()
    monkeypatch.setattr(time, "time", clock.time)

    bar = click.progressbar(range(10), show_rate=True)
    bar.pos = 5
    clock.advance_time(2.0)
    assert bar.format_rate() == "2.5 it/s"

    bar.pos = 1
    clock.advance_time(1.0)  # total elapsed = 3.0s -> 0.333...
    assert bar.format_rate() == "0.3 it/s"


def test_progressbar_format_rate_zero_pos_and_zero_elapsed_guard(monkeypatch) -> None:
    """[REQ-003-2] format_rate returns empty string when pos <= 0 or elapsed <= 0."""
    clock = FakeClock()
    monkeypatch.setattr(time, "time", clock.time)

    bar = click.progressbar(range(5), width=8, show_rate=True, show_pos=True)
    # pos == 0 and elapsed == 0
    assert bar.format_rate() == ""
    assert bar.format_progress_line() == "  [--------]  0/5"

    # pos == 0 with positive elapsed
    clock.advance_time(5.0)
    assert bar.format_rate() == ""

    # pos > 0 with zero elapsed
    bar2 = click.progressbar(range(5), width=8, show_rate=True)
    bar2.pos = 2
    assert bar2.format_rate() == ""

    # negative elapsed
    clock.now -= 1.0
    assert bar2.format_rate() == ""


def test_progressbar_rate_custom_unit_and_indeterminate_length(runner, monkeypatch) -> None:
    """[REQ-003-1] [REQ-003-3] Custom unit and indeterminate length=None render throughput via progressbar()."""
    clock = FakeClock()
    monkeypatch.setattr(time, "time", clock.time)
    monkeypatch.setattr(click._termui_impl, "isatty", lambda _: True)

    @click.command()
    def cli() -> None:
        items = (i for i in range(4))
        with click.progressbar(items, show_rate=True, unit="MB") as bar:
            for _ in bar:
                clock.advance_time(0.5)
                click.echo()

    result = runner.invoke(cli, [])
    assert result.exit_code == 0
    assert "2.0 MB/s" in result.output


def test_progressbar_rate_visible_after_completion_and_before_item_show_func(
    runner, monkeypatch
) -> None:
    """[REQ-003-3] Throughput appears before item_show_func and stays visible after completion."""
    clock = FakeClock()
    monkeypatch.setattr(time, "time", clock.time)
    monkeypatch.setattr(click._termui_impl, "isatty", lambda _: True)

    captured_lines: list[str] = []

    @click.command()
    def cli() -> None:
        with click.progressbar(
            range(4),
            width=8,
            show_rate=True,
            unit="files",
            item_show_func=lambda x: f"item={x}" if x is not None else None,
        ) as bar:
            for _ in bar:
                clock.advance_time(0.5)
                captured_lines.append(bar.format_progress_line())
                click.echo()
        captured_lines.append(bar.format_progress_line())
        assert bar.finished is True

    result = runner.invoke(cli, [])
    assert result.exit_code == 0

    # Iteration 1: pos=1, elapsed=1.0s -> 1.0 files/s before item=1
    line_after_step = captured_lines[1]
    assert "1.0 files/s" in line_after_step
    assert "item=1" in line_after_step
    assert line_after_step.index("1.0 files/s") < line_after_step.index("item=1")
    assert line_after_step.endswith("item=1")

    # After completion (finished=True, pos=4, elapsed=2.0s -> 2.0 files/s): rate remains visible
    final_line = captured_lines[-1]
    assert "2.0 files/s" in final_line


def test_progressbar_format_pos_unchanged_with_custom_unit(monkeypatch) -> None:
    """[REQ-003-4] format_pos() remains unchanged regardless of unit and show_rate."""
    clock = FakeClock()
    monkeypatch.setattr(time, "time", clock.time)

    bar = click.progressbar(range(10), show_pos=True, show_rate=True, unit="KB", width=8)
    bar.pos = 3
    clock.advance_time(1.5)
    assert bar.format_pos() == "3/10"
    assert "3/10" in bar.format_progress_line()
    assert "2.0 KB/s" in bar.format_progress_line()
