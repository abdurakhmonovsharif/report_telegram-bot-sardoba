"""Reading the date a person types (or taps) for a report.

One pure function, ``parse_user_date``, does all the work so it can be tested
without Telegram. It understands the ways people write a date in a chat:

* ``2026-12-09`` (ISO, year first)
* ``09.12.2026``, ``9.12.26``, ``09/12/2026``, ``9-12-2026`` (day first)
* ``9.12``, ``9/12``, ``9 12`` (no year: the current one, or last year when
  that would put the date more than a week ahead, e.g. 31.12 in early January)
* the words bugun / kecha / сегодня / вчера / today / yesterday

It then refuses dates in the future and dates more than ``MAX_AGE_DAYS`` old,
because a mistyped year (02.02.2002) or month (11.12 for 11.11) is the usual
mistake.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

TASHKENT = ZoneInfo("Asia/Tashkent")
MAX_AGE_DAYS = 31
NO_YEAR_LOOKAHEAD_DAYS = 7

INVALID = "invalid"
FUTURE = "future"
TOO_OLD = "too_old"

_WORDS = {
    "bugun": 0, "бугун": 0, "сегодня": 0, "today": 0,
    "kecha": 1, "кеча": 1, "вчера": 1, "yesterday": 1,
    "o'tgan kun": 2, "oldingi kun": 2, "позавчера": 2,
}
_ISO = re.compile(r"(\d{4})[-./](\d{1,2})[-./](\d{1,2})")
_DAY_FIRST = re.compile(r"(\d{1,2})[\s./,-]+(\d{1,2})(?:[\s./,-]+(\d{2}|\d{4}))?")


@dataclass(frozen=True)
class DateResult:
    value: date | None = None
    error: str | None = None


def tashkent_today() -> date:
    return datetime.now(TASHKENT).date()


def _build(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_user_date(text: str | None, today: date | None = None) -> DateResult:
    today = today or tashkent_today()
    raw = (text or "").strip().lower().replace("‘", "'").replace("’", "'").rstrip(".")
    if not raw:
        return DateResult(error=INVALID)

    if raw in _WORDS:
        return DateResult(value=today - timedelta(days=_WORDS[raw]))

    value: date | None = None
    if match := _ISO.fullmatch(raw):
        value = _build(int(match[1]), int(match[2]), int(match[3]))
    elif match := _DAY_FIRST.fullmatch(raw):
        day, month, year_text = int(match[1]), int(match[2]), match[3]
        if year_text is None:
            value = _build(today.year, month, day)
            if value is not None and value > today + timedelta(days=NO_YEAR_LOOKAHEAD_DAYS):
                value = _build(today.year - 1, month, day)
        else:
            year = int(year_text)
            value = _build(2000 + year if year < 100 else year, month, day)

    if value is None:
        return DateResult(error=INVALID)
    if value > today:
        return DateResult(error=FUTURE)
    if value < today - timedelta(days=MAX_AGE_DAYS):
        return DateResult(error=TOO_OLD)
    return DateResult(value=value)


def quick_dates(today: date | None = None) -> list[date]:
    """Today, yesterday and the day before: the buttons under the prompt."""
    today = today or tashkent_today()
    return [today - timedelta(days=offset) for offset in range(3)]
