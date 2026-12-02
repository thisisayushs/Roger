import sqlite3
from datetime import date

from core.tools.flights import FlightSearch, fare

TODAY = date(2026, 12, 2)


def test_search_is_sorted_and_respects_filters(db_path):
    s = FlightSearch(sqlite3.connect(db_path), today=TODAY)
    day = date(2026, 12, 11)
    all_opts = s.search("MXP", "ZRH", day)
    assert all_opts, "the demo route MXP-ZRH should fly on this date"
    prices = [f.price_per_person_eur for f in all_opts]
    assert prices == sorted(prices)
    assert all(f.via is None for f in s.search("MXP", "ZRH", day, direct_only=True))
    for f in s.search("MXP", "ZRH", day, time_pref="morning"):
        assert 5 <= f.depart_local.hour < 12


def test_arrival_uses_destination_time_zone(db_path):
    s = FlightSearch(sqlite3.connect(db_path), today=TODAY)
    for f in s.search("VCE", "JFK", date(2027, 1, 14)) or s.search("VCE", "JFK", date(2027, 1, 15)):
        assert str(f.arrive_local.tzinfo) == "America/New_York"


def test_fares_are_deterministic_and_rise_close_to_departure():
    far = fare(100, "LG1", date(2027, 2, 10), TODAY, "economy")
    assert far == fare(100, "LG1", date(2027, 2, 10), TODAY, "economy")
    near = fare(100, "LG1", date(2026, 12, 3), TODAY, "economy")
    assert near > far
    assert fare(100, "LG1", date(2027, 2, 10), TODAY, "business") > far


def test_demo_history_exists(db_path):
    rows = dict(sqlite3.connect(db_path).execute(
        "SELECT status, COUNT(*) FROM bookings GROUP BY status").fetchall())
    assert rows["flown"] > 20 and rows["confirmed"] >= 2 and rows["cancelled"] >= 1
