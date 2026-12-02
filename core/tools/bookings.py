"""Bookings store. Only the dialogue manager calls the write functions, after confirmation."""

from __future__ import annotations

import random
import sqlite3
import string
from dataclasses import dataclass
from datetime import datetime

from core.tools.flights import FlightOption

_REF_ALPHABET = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"


@dataclass
class Booking:
    ref: str
    passenger_name: str
    flight_no: str
    airline: str
    origin: str
    dest: str
    via: str | None
    depart_local: str
    arrive_local: str
    cabin: str
    passengers: int
    price_eur: float
    status: str


class BookingStore:
    def __init__(self, conn: sqlite3.Connection, user_id: str):
        self.conn = conn
        self.user_id = user_id

    def _new_ref(self) -> str:
        while True:
            ref = "".join(random.choice(_REF_ALPHABET) for _ in range(6))
            if not self.conn.execute("SELECT 1 FROM bookings WHERE ref = ?", (ref,)).fetchone():
                return ref

    def create(self, flight: FlightOption, passenger_name: str) -> Booking:
        ref = self._new_ref()
        self.conn.execute(
            "INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (ref, self.user_id, passenger_name, flight.flight_no, flight.airline, flight.origin,
             flight.dest, flight.via, flight.depart_local.isoformat(), flight.arrive_local.isoformat(),
             flight.cabin, flight.passengers, flight.total_price_eur, "confirmed",
             datetime.now().isoformat(timespec="seconds")),
        )
        self.conn.commit()
        return self.get(ref)

    def get(self, ref: str) -> Booking | None:
        row = self.conn.execute(
            "SELECT ref, passenger_name, flight_no, airline, origin, dest, via, depart_local, "
            "arrive_local, cabin, passengers, price_eur, status FROM bookings "
            "WHERE ref = ? AND user_id = ?",
            (ref.upper(), self.user_id),
        ).fetchone()
        return Booking(*row) if row else None

    def upcoming(self, now: datetime | None = None) -> list[Booking]:
        now_iso = (now or datetime.now()).isoformat()
        rows = self.conn.execute(
            "SELECT ref, passenger_name, flight_no, airline, origin, dest, via, depart_local, "
            "arrive_local, cabin, passengers, price_eur, status FROM bookings "
            "WHERE user_id = ? AND status = 'confirmed' AND depart_local >= ? ORDER BY depart_local",
            (self.user_id, now_iso[:16]),
        ).fetchall()
        return [Booking(*r) for r in rows]
