"""Deterministic mock data: a flight timetable plus one user's bookings and flight history.

Run `python -m core.tools.mockdata` to (re)build data/roger.sqlite.

The timetable is a weekly schedule (like a real airline's), so searches work for any
future date. Airlines are fictional. Prices depend on the date, the days left before
departure and the cabin, and are computed deterministically at search time.
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import string
from datetime import date, datetime, timedelta
from pathlib import Path

from core.tools.airports import DATA_DIR, distance_km, load_airports

DEFAULT_DB = DATA_DIR / "roger.sqlite"
REFERENCE_DATE = date(2026, 12, 1)  # "today" when the flight history was generated
DEMO_USER = "u1"
DEMO_PASSENGER = "Alex Rossi"
HOME_AIRPORTS = ["MXP", "VRN", "VCE"]

AIRLINES = {
    "AL": "Alpina Air",
    "LG": "Lagoon Airways",
    "NW": "Nordwind",
    "MR": "Meridian",
    "SK": "Skyline Atlantic",
}
LONG_HAUL = {"JFK", "SFO", "DXB", "SIN", "NRT", "HND"}
HUBS = ["ZRH", "MUC", "FRA", "CDG", "LHR", "AMS", "FCO", "IST", "MAD"]

SCHEMA = """
CREATE TABLE routes (
    flight_no TEXT PRIMARY KEY,
    airline TEXT NOT NULL,
    origin TEXT NOT NULL,
    dest TEXT NOT NULL,
    via TEXT,
    dep_minute INTEGER NOT NULL,      -- local departure time, minutes after midnight
    duration_min INTEGER NOT NULL,
    days TEXT NOT NULL,               -- 7 chars Mon..Sun, '1' = operates
    base_price_eur REAL NOT NULL
);
CREATE INDEX routes_od ON routes(origin, dest);

CREATE TABLE bookings (
    ref TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    passenger_name TEXT NOT NULL,
    flight_no TEXT NOT NULL,
    airline TEXT NOT NULL,
    origin TEXT NOT NULL,
    dest TEXT NOT NULL,
    via TEXT,
    depart_local TEXT NOT NULL,       -- ISO datetime in the origin's time zone
    arrive_local TEXT NOT NULL,       -- ISO datetime in the destination's time zone
    cabin TEXT NOT NULL,
    passengers INTEGER NOT NULL,
    price_eur REAL NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('confirmed', 'cancelled', 'flown')),
    booked_at TEXT NOT NULL
);
CREATE INDEX bookings_user ON bookings(user_id, depart_local);
"""


def _duration(dist: float) -> int:
    """Block time: cruise at ~780 km/h plus taxi, climb and descent."""
    return int(round((dist / 780 * 60 + 35) / 5) * 5)


def _days(rng: random.Random) -> str:
    pattern = rng.choice(["1111111", "1111111", "1111100", "1010101", "0111111", "1111110"])
    return pattern


def build_routes(rng: random.Random) -> list[tuple]:
    airports = load_airports()
    codes = sorted(airports)
    routes: list[tuple] = []
    counters = {code: 100 for code in AIRLINES}

    def add(origin: str, dest: str, via: str | None, dep: int, dur: int, price: float) -> None:
        airline = rng.choice(list(AIRLINES))
        counters[airline] += rng.randint(1, 7)
        routes.append(
            (f"{airline}{counters[airline]}", AIRLINES[airline], origin, dest, via, dep, dur,
             _days(rng), round(price, 2))
        )

    def direct_price(dist: float, long_haul: bool) -> float:
        base = 150 + 0.07 * dist if long_haul else 40 + 0.09 * dist
        return base * rng.uniform(0.75, 1.3)

    for o in codes:
        for d in codes:
            if o == d:
                continue
            a, b = airports[o], airports[d]
            dist = distance_km(a, b)
            if a.city == b.city or dist < 120:
                continue
            long_haul = o in LONG_HAUL or d in LONG_HAUL
            if o in LONG_HAUL and d in LONG_HAUL:
                continue
            can_direct = not long_haul or o in HUBS or d in HUBS
            n_direct = rng.choice([0, 1, 2, 2, 3]) if can_direct else 0
            if long_haul and can_direct:
                n_direct = rng.choice([1, 1, 2])
            for _ in range(n_direct):
                dep = rng.choice(range(6 * 60, 22 * 60, 5)) if not long_haul else rng.choice(
                    range(9 * 60, 23 * 60, 5)
                )
                add(o, d, None, dep, _duration(dist), direct_price(dist, long_haul))
            # One-stop options via a hub; always at least one when there is no direct flight.
            n_via = 1 if n_direct == 0 else rng.choice([0, 0, 1])
            hubs = [
                h for h in HUBS
                if h not in (o, d)
                and airports[h].city not in (a.city, b.city)
                # keep connections plausible: at most 40% (or 600 km) longer than flying direct
                and distance_km(a, airports[h]) + distance_km(airports[h], b) <= max(1.4 * dist, dist + 600)
            ]
            for hub in rng.sample(hubs, k=min(n_via, len(hubs))):
                h = airports[hub]
                leg1, leg2 = distance_km(a, h), distance_km(h, b)
                layover = rng.choice(range(60, 165, 15))
                dur = _duration(leg1) + layover + _duration(leg2)
                dep = rng.choice(range(6 * 60, 20 * 60, 5))
                add(o, d, hub, dep, dur, 0.85 * direct_price(leg1 + leg2, long_haul))
    return routes


def _ref(rng: random.Random) -> str:
    alphabet = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    return "".join(rng.choice(alphabet) for _ in range(6))


def build_history(conn: sqlite3.Connection, rng: random.Random, today: date) -> None:
    """About two years of round trips for the demo user, plus two upcoming bookings."""
    from core.tools.flights import FlightSearch  # local import: flights needs the routes table

    search = FlightSearch(conn, today=today - timedelta(days=800))
    favourites = ["ZRH", "LHR", "CDG", "BCN", "AMS", "MUC", "LIS", "ATH", "PRG", "BER",
                  "VIE", "CPH", "MAD", "JFK", "DXB", "DUB", "FCO", "NAP"]
    start = today - timedelta(days=700)
    day = start
    trips = []
    while day < today - timedelta(days=10):
        home = rng.choice(HOME_AIRPORTS)
        dest = rng.choice(favourites)
        stay = rng.choice([2, 3, 4, 5, 7, 10])
        trips.append((home, dest, day, day + timedelta(days=stay)))
        day += timedelta(days=rng.randint(18, 45))

    def book(origin: str, dest: str, when: date, status: str, cabin: str = "economy") -> None:
        options = []
        for shift in range(4):  # not every route flies daily: take the next day with a flight
            options = search.search(origin, dest, when + timedelta(days=shift), cabin=cabin)
            if options:
                break
        if not options:
            return
        f = rng.choice(options[:3])
        booked_at = datetime.combine(when - timedelta(days=rng.randint(7, 60)), datetime.min.time())
        conn.execute(
            "INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (_ref(rng), DEMO_USER, DEMO_PASSENGER, f.flight_no, f.airline, f.origin, f.dest,
             f.via, f.depart_local.isoformat(), f.arrive_local.isoformat(), cabin, 1,
             f.total_price_eur, status, booked_at.isoformat()),
        )

    cancelled_idx = rng.randrange(len(trips))
    for i, (home, dest, out_day, back_day) in enumerate(trips):
        status = "cancelled" if i == cancelled_idx else "flown"
        book(home, dest, out_day, status)
        book(dest, home, back_day, status)

    # Upcoming trips: a short hop and a long-haul one (useful for jet-lag planning).
    book("MXP", "ZRH", today + timedelta(days=17), "confirmed")
    book("ZRH", "MXP", today + timedelta(days=20), "confirmed")
    book("VCE", "JFK", today + timedelta(days=44), "confirmed", cabin="premium")
    book("JFK", "VCE", today + timedelta(days=52), "confirmed", cabin="premium")


def build_database(path: str | Path = DEFAULT_DB, today: date = REFERENCE_DATE, seed: int = 7) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    rng = random.Random(seed)
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO routes VALUES (?,?,?,?,?,?,?,?,?)", build_routes(rng))
    build_history(conn, rng, today)
    conn.commit()
    conn.close()
    return path


def ensure_database(path: str | Path = DEFAULT_DB) -> Path:
    path = Path(path)
    if not path.exists():
        build_database(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Roger's mock flight database.")
    parser.add_argument("--path", default=str(DEFAULT_DB))
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()
    path = build_database(args.path, seed=args.seed)
    conn = sqlite3.connect(path)
    n_routes = conn.execute("SELECT COUNT(*) FROM routes").fetchone()[0]
    n_bookings = conn.execute("SELECT status, COUNT(*) FROM bookings GROUP BY status").fetchall()
    print(f"Built {path}: {n_routes} routes, bookings by status {dict(n_bookings)}")


if __name__ == "__main__":
    main()
