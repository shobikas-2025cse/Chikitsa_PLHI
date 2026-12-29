"""Strict parsing and normalization for dates printed on medical reports."""

from __future__ import annotations

import calendar
import re
from datetime import date


_MONTHS = {
    name.casefold(): index
    for index, name in enumerate(calendar.month_name)
    if name
}
_MONTHS.update({
    name.casefold(): index
    for index, name in enumerate(calendar.month_abbr)
    if name
})
_NUMERIC_DATE = re.compile(r"(?<!\d)(\d{1,4})[./-](\d{1,2})[./-](\d{2,4})(?!\d)")
_MONTH_DATE = re.compile(
    r"(?i)(?<![\w])([A-Za-z]+)\.?[\s-]+(\d{1,2})(?:st|nd|rd|th)?[,]?[\s-]+(\d{4})(?!\d)"
)
_DAY_MONTH_DATE = re.compile(
    r"(?i)(?<![\w])(\d{1,2})(?:st|nd|rd|th)?[\s-]+([A-Za-z]+)\.?[,]?[\s-]+(\d{4})(?!\d)"
)


def _date_from_month(month_text: str, day_text: str, year_text: str) -> date | None:
    month = _MONTHS.get(month_text.rstrip(".").casefold())
    if month is None:
        return None
    try:
        return date(int(year_text), month, int(day_text))
    except ValueError:
        return None


def parse_report_date(value: object) -> date | None:
    """Parse one unambiguous printed date; return ``None`` for missing/invalid input.

    Numeric day-first forms follow the supported DD/MM/YYYY and DD-MM-YYYY
    conventions. ISO year-first input is handled separately. Two-digit years
    and strings containing multiple date candidates are rejected as ambiguous.
    """
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    candidates: list[date | None] = []
    for match in _NUMERIC_DATE.finditer(text):
        first, second, third = match.groups()
        if len(first) == 4:
            year, month, day = first, second, third
        else:
            day, month, year = first, second, third
        if len(year) != 4:
            candidates.append(None)
            continue
        try:
            candidates.append(date(int(year), int(month), int(day)))
        except ValueError:
            candidates.append(None)
    for pattern, month_first in ((_MONTH_DATE, True), (_DAY_MONTH_DATE, False)):
        for match in pattern.finditer(text):
            first, second, year = match.groups()
            candidates.append(
                _date_from_month(first, second, year)
                if month_first
                else _date_from_month(second, first, year)
            )
    if not candidates:
        return None
    if len(candidates) != 1:
        return None
    return candidates[0]


def normalize_report_date(value: object) -> str | None:
    """Return an ISO date only when exactly one valid date is identifiable."""
    parsed = parse_report_date(value)
    return parsed.isoformat() if parsed else None
