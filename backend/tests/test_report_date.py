from datetime import date

import pytest

from backend.services.report_date import normalize_report_date, parse_report_date


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("15/11/2026", date(2026, 11, 15)),
        ("15-11-2026", date(2026, 11, 15)),
        ("2026-11-15", date(2026, 11, 15)),
        ("November 15, 2026", date(2026, 11, 15)),
        ("15 Nov 2026", date(2026, 11, 15)),
        ("15-Nov-2026", date(2026, 11, 15)),
        ("Nov-15-2026", date(2026, 11, 15)),
        ("Collected on 15/11/2026", date(2026, 11, 15)),
    ],
)
def test_parse_report_date_supported_formats(source, expected):
    assert parse_report_date(source) == expected
    assert normalize_report_date(source) == "2026-11-15"


@pytest.mark.parametrize(
    "source",
    [None, "", "not a date", "31/02/2026", "15/11/26", "15/11/2026 and 16/11/2026"],
)
def test_invalid_missing_or_ambiguous_report_date_is_not_guessed(source):
    assert parse_report_date(source) is None
    assert normalize_report_date(source) is None
