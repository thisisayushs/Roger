from datetime import date

import pytest

from core.nlu import normalize as N
from core.tools.airports import resolve_airport

TODAY = date(2026, 12, 2)  # Wednesday


@pytest.mark.parametrize("text,expected", [
    ("friday", date(2026, 12, 4)),
    ("this friday", date(2026, 12, 4)),
    ("next friday", date(2026, 12, 11)),
    ("tomorrow", date(2026, 12, 3)),
    ("18 December", date(2026, 12, 18)),
    ("on the 18th", date(2026, 12, 18)),
    ("2026-12-18", date(2026, 12, 18)),
])
def test_dates(text, expected):
    assert N.normalize_date(text, TODAY).value == expected


def test_past_and_far_dates_are_flagged():
    assert N.normalize_date("yesterday", TODAY).error == "past_date"
    assert N.normalize_date("2028-01-01", TODAY).error == "too_far"
    assert N.normalize_date("blorp", TODAY).error == "unparsable"


@pytest.mark.parametrize("text,expected", [("two of us", 2), ("3", 3), (4, 4), ("just me", 1)])
def test_counts(text, expected):
    assert N.normalize_count(text).value == expected


def test_choices():
    assert N.normalize_choice("business class please", N.CABINS).value == "business"
    assert N.normalize_choice("in the morning", N.TIME_PREFS).value == "morning"
    assert N.normalize_bool("nonstop").value is True


@pytest.mark.parametrize("text,codes", [
    ("Milan", ["MXP", "LIN"]),
    ("Zürich airport", ["ZRH"]),
    ("heathrow", ["LHR"]),
    ("LHR", ["LHR"]),
    ("paris orly", ["ORY"]),
    ("New York", ["JFK"]),
    ("Atlantis", []),
])
def test_airports(text, codes):
    assert resolve_airport(text) == codes


OPTIONS = [
    {"flight_no": "LG1294", "depart_local": "2026-12-11T10:20:00+01:00", "total_price_eur": 107.0, "duration_min": 50},
    {"flight_no": "SK1160", "depart_local": "2026-12-11T13:10:00+01:00", "total_price_eur": 104.6, "duration_min": 50},
    {"flight_no": "NW1322", "depart_local": "2026-12-11T07:55:00+01:00", "total_price_eur": 345.8, "duration_min": 395},
]


@pytest.mark.parametrize("text,index", [
    ("the second one", 1), ("LG1294", 0), ("lg 1294", 0), ("the 13:10 one", 1),
    ("cheapest", 1), ("the earliest", 2), ("3", 2), ("the last one", 2),
])
def test_flight_choice(text, index):
    assert N.resolve_flight_choice(text, OPTIONS).value == index


def test_flight_choice_no_match():
    assert N.resolve_flight_choice("the 23:59 one", OPTIONS).error == "no_match"
