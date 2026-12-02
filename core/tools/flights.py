"""Flight search over the weekly timetable with deterministic, date-dependent fares."""

from __future__ import annotations

import hashlib
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from core.tools.airports import get_airport

CABIN_MULTIPLIER = {"economy": 1.0, "premium": 1.8, "business": 3.5}
TIME_WINDOWS = {  # local departure time windows, minutes after midnight
    "morning": (5 * 60, 12 * 60),
    "afternoon": (12 * 60, 18 * 60),
    "evening": (18 * 60, 24 * 60),
}


@dataclass
class FlightOption:
    flight_no: str
    airline: str
    origin: str
    dest: str
    via: str | None
    depart_local: datetime
    arrive_local: datetime
    duration_min: int
    cabin: str
    passengers: int
    price_per_person_eur: float
    total_price_eur: float

    @property
    def stops(self) -> int:
        return 0 if self.via is None else 1

    def to_dict(self) -> dict:
        d = asdict(self)
        d["depart_local"] = self.depart_local.isoformat()
        d["arrive_local"] = self.arrive_local.isoformat()
        d["stops"] = self.stops
        return d


def _noise(*parts: object) -> float:
    """Deterministic pseudo-random number in [0, 1) from the given parts."""
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def fare(base_eur: float, flight_no: str, day: date, today: date, cabin: str) -> float:
    days_ahead = max((day - today).days, 0)
    late_booking = 0.6 * max(0, 21 - days_ahead) / 21  # up to +60% inside three weeks
    weekend = 0.15 if day.weekday() in (4, 6) else 0.0  # Friday and Sunday peaks
    jitter = 0.2 * _noise(flight_no, day.isoformat()) - 0.1
    return round(base_eur * (1 + late_booking + weekend + jitter) * CABIN_MULTIPLIER[cabin], 2)


class FlightSearch:
    def __init__(self, conn: sqlite3.Connection, today: date | None = None):
        self.conn = conn
        self.today = today or date.today()

    def search(
        self,
        origin: str,
        dest: str,
        day: date,
        passengers: int = 1,
        cabin: str = "economy",
        time_pref: str | None = None,
        max_price: float | None = None,
        direct_only: bool = False,
    ) -> list[FlightOption]:
        """All flights on `day` (origin local date), cheapest first."""
        rows = self.conn.execute(
            "SELECT flight_no, airline, origin, dest, via, dep_minute, duration_min, days, "
            "base_price_eur FROM routes WHERE origin = ? AND dest = ?",
            (origin, dest),
        ).fetchall()
        o_tz = ZoneInfo(get_airport(origin).tz)
        d_tz = ZoneInfo(get_airport(dest).tz)
        options = []
        for flight_no, airline, o, d, via, dep_min, dur, days, base in rows:
            if days[day.weekday()] != "1":
                continue
            if direct_only and via:
                continue
            if time_pref in TIME_WINDOWS:
                lo, hi = TIME_WINDOWS[time_pref]
                if not lo <= dep_min < hi:
                    continue
            dep = datetime.combine(day, datetime.min.time(), tzinfo=o_tz) + timedelta(minutes=dep_min)
            arr = (dep + timedelta(minutes=dur)).astimezone(d_tz)
            pp = fare(base, flight_no, day, self.today, cabin)
            total = round(pp * passengers, 2)
            if max_price is not None and pp > max_price:
                continue
            options.append(
                FlightOption(flight_no, airline, o, d, via, dep, arr, dur, cabin, passengers, pp, total)
            )
        return sorted(options, key=lambda f: (f.price_per_person_eur, f.depart_local))

    def get(self, flight_no: str, day: date, cabin: str = "economy", passengers: int = 1) -> FlightOption | None:
        row = self.conn.execute("SELECT origin, dest FROM routes WHERE flight_no = ?", (flight_no,)).fetchone()
        if not row:
            return None
        for f in self.search(row[0], row[1], day, passengers=passengers, cabin=cabin):
            if f.flight_no == flight_no:
                return f
        return None
