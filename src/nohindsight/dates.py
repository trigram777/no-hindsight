"""Moving dates by whole weeks, and taking them out of text."""

from __future__ import annotations

import datetime as dt
import re

WEEKS = 20 * 52
"""20 x 364 days: every weekday stays a weekday, and the season moves by less than a month."""

_MONTH = (
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December"
    r"|(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\b\.?)"
)
_HOLIDAY = (
    r"(?:New Year(?:'s)?(?: Eve| Day)?|Martin Luther King(?:,? Jr\.?)?(?: Day)?|MLK Day"
    r"|Presidents'? Day|Washington's Birthday|Good Friday|Easter(?: Monday)?|Memorial Day"
    r"|Juneteenth|Independence Day|Fourth of July|Labor Day|Columbus Day|Veterans Day"
    r"|Thanksgiving(?: Day)?|Black Friday|Christmas(?: Eve| Day)?|Boxing Day)"
)
_DATED = re.compile(
    "|".join(
        (
            r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?\b",
            r"\b\d{1,2}/\d{1,2}/(?:\d{4}|\d{2})\b",
            r"\b(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\b",
            rf"\b(?:\d{{1,2}}(?:st|nd|rd|th)?\s+)?{_MONTH}(?:\s+\d{{1,2}}(?:st|nd|rd|th)?\b)?"
            r"(?:,?\s+\d{4}\b)?",
            r"\b(?:Q[1-4]|(?:[1-4](?:st|nd|rd|th)|[Ff]irst|[Ss]econd|[Tt]hird|[Ff]ourth)"
            r"\s+[Qq]uarter)(?:\s+(?:of\s+)?\d{4})?\b",
            rf"\b{_HOLIDAY}\b",
            r"\b(?:19|20)\d{2}\b",
        )
    )
)


def shift(date: str, weeks: int) -> str:
    return (dt.date.fromisoformat(date) + dt.timedelta(weeks=weeks)).isoformat()


def is_date(text: str) -> bool:
    try:
        return dt.date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def find(text: str) -> list[str]:
    """Everything in a text that says when it was written about: dates, months, quarters, years
    and US holidays. It errs on the side of finding too much ("May" at the start of a sentence)."""
    return [match.group() for match in _DATED.finditer(text)]


def scrub(text: str) -> str:
    return _DATED.sub("[date]", text)
