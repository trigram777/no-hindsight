import datetime as dt

import pytest

from nohindsight import dates


def test_a_shift_keeps_the_weekday_and_nearly_the_season():
    for day in ("2024-02-29", "2026-07-03", "2026-12-31"):
        moved = dt.date.fromisoformat(dates.shift(day, dates.WEEKS))
        assert (moved - dt.date.fromisoformat(day)).days == 20 * 364
        assert moved.weekday() == dt.date.fromisoformat(day).weekday()


@pytest.mark.parametrize(
    ("text", "clean"),
    [
        ("CPI for September 2026", "CPI for [date]"),
        ("the 16 Sep meeting", "the [date] meeting"),
        ("Minutes of March 17-18", "Minutes of [date]-18"),
        ("GDP, 3rd Quarter 2026 (advance)", "GDP, [date] (advance)"),
        ("Q3 earnings", "[date] earnings"),
        ("closed for Thanksgiving Day", "closed for [date]"),
        ("as of 2026-07-01T08:30", "as of [date]"),
        ("filed 7/4/26, run 20260704", "filed [date], run [date]"),
        ("the 2008 crisis", "the [date] crisis"),
        ("it may march on, second to none, at 1850.25", None),
    ],
)
def test_text_loses_its_dates_and_nothing_else(text, clean):
    assert dates.scrub(text) == (clean or text)
    assert bool(dates.find(text)) == bool(clean)
