"""Rule-based dialogue manager (notebook 3): picks the next best action and calls tools.

Book, modify and cancel only ever run here, after an explicit `affirm` to a
`confirmation(...)` action, so the LLM can never change a booking on its own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from core.state import DialogueState
from core.tools.bookings import BookingStore
from core.tools.flights import FlightOption, FlightSearch

FLIGHT_INTENTS = {"search_flights", "book_flight"}
SEARCH_REQUIRED_ORDER = ["destination", "origin", "depart_date"]  # ask one at a time
MAX_SHOWN = 3  # never list more than this: avoids an over-informative system (notebook 6)


@dataclass
class Action:
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    data: Any = None  # tool results for the NLG ("External Knowledge", notebook 7)

    def __str__(self) -> str:
        inner = ", ".join(str(v) for v in self.args.values() if not isinstance(v, (list, dict)))
        return f"{self.name}({inner})"


class RuleDM:
    def __init__(self, flights: FlightSearch, bookings: BookingStore):
        self.flights = flights
        self.bookings = bookings

    def next_action(self, state: DialogueState) -> Action:
        act = state.last_user_act
        task_active = state.intent is not None

        # 1. Pending confirmation: only an explicit yes commits.
        if state.pending_confirmation:
            if act == "affirm":
                return self._execute(state)
            if act == "deny":
                state.pending_confirmation = None
                return Action("ask_change", {"intent": state.intent})
            if act in {"out_of_domain", "parse_error", "greeting", "thanks", "ask_capabilities"}:
                return self._confirm(state, reprompt=True)

        # 2. Conversational acts.
        if act == "goodbye":
            return Action("goodbye")
        if act == "ask_capabilities":
            return Action("capabilities")
        if act in {"out_of_domain", "parse_error"}:
            follow = self._task_step(state, dry_run=True) if task_active else None
            reason = "out_of_domain" if act == "out_of_domain" else "not_understood"
            return Action("fallback", {"reason": reason}, data={"resume": follow})
        if act in {"greeting", "thanks"} and not task_active:
            return Action("greet" if act == "greeting" else "welcome")
        if act in {"affirm", "deny"} and not task_active:
            return Action("fallback", {"reason": "nothing_to_confirm"})
        if act == "deny":
            return Action("ask_change", {"intent": state.intent})
        if not task_active:
            return Action("greet")

        # 3. Task intents not built yet.
        if state.intent not in FLIGHT_INTENTS:
            return Action("not_supported_yet", {"intent": state.intent})

        return self._task_step(state)

    # -- flight task ---------------------------------------------------------------------

    def _task_step(self, state: DialogueState, dry_run: bool = False) -> Action:
        if state.candidates:
            slot, options = next(iter(state.candidates.items()))
            return Action("disambiguate", {"slot": slot}, data={"options": options})
        if state.slot_errors:
            slot, reason = next(iter(state.slot_errors.items()))
            return Action("invalid_value", {"slot": slot, "reason": reason},
                          data={"raw": state.raw_values.get(slot)})
        for slot in SEARCH_REQUIRED_ORDER:
            if not state.slots.get(slot):
                return Action("request_info", {"slot": slot})
        if dry_run:
            return Action("resume", {"intent": state.intent})

        if state.intent == "search_flights" or not state.last_results:
            return self._search(state)

        # book_flight
        if state.slots.get("flight_choice") is None:
            return Action("request_info", {"slot": "flight_choice"}, data={"options": state.last_results})
        if not state.slots.get("passenger_name"):
            return Action("request_info", {"slot": "passenger_name"})
        return self._confirm(state)

    def _search(self, state: DialogueState) -> Action:
        s = state.slots
        query = dict(
            origin=s["origin"], dest=s["destination"], day=s["depart_date"],
            passengers=s.get("passengers") or 1, cabin=s.get("cabin") or "economy",
            time_pref=s.get("time_pref"), max_price=s.get("max_price"),
            direct_only=bool(s.get("direct_only")),
        )
        options = self.flights.search(**query)
        relaxed: list[str] = []
        if not options:
            # Relax optional constraints one at a time, then try nearby dates.
            for key, neutral in (("direct_only", False), ("time_pref", None), ("max_price", None)):
                if query[key] not in (None, False):
                    query[key] = neutral
                    relaxed.append(key)
                    options = self.flights.search(**query)
                    if options:
                        break
        if not options:
            nearby = self._nearby_dates(query)
            state.last_results = None
            return Action("no_results", {"intent": "search_flights"}, data={"nearby": nearby})

        shown = [f.to_dict() for f in options[:MAX_SHOWN]]
        state.last_results = shown
        state.intent = "search_flights"
        return Action("present_results", {"count": len(shown)},
                      data={"options": shown, "total_found": len(options), "relaxed": relaxed})

    def _nearby_dates(self, query: dict) -> list[dict]:
        out = []
        for delta in (-2, -1, 1, 2, 3):
            day = query["day"] + timedelta(days=delta)
            if day < self.flights.today:
                continue
            found = self.flights.search(**{**query, "day": day})
            if found:
                out.append({"date": day.isoformat(), "cheapest_eur": found[0].price_per_person_eur})
        return out[:3]

    def _chosen(self, state: DialogueState) -> dict:
        return state.last_results[state.slots["flight_choice"]]

    def _confirm(self, state: DialogueState, reprompt: bool = False) -> Action:
        state.pending_confirmation = "book_flight"
        return Action("confirmation", {"intent": "book_flight"},
                      data={"flight": self._chosen(state), "passenger_name": state.slots["passenger_name"],
                            "reprompt": reprompt})

    def _execute(self, state: DialogueState) -> Action:
        state.pending_confirmation = None
        chosen = self._chosen(state)
        day = date.fromisoformat(chosen["depart_local"][:10])
        flight: FlightOption | None = self.flights.get(
            chosen["flight_no"], day, cabin=chosen["cabin"], passengers=chosen["passengers"]
        )
        if flight is None:
            return Action("booking_failed", {"reason": "flight_unavailable"})
        booking = self.bookings.create(flight, state.slots["passenger_name"])
        state.last_booking_ref = booking.ref

        return_date = state.slots.get("return_date")
        follow_up = None
        if return_date:
            # Mixed initiative: start the return search straight away.
            origin, dest = state.slots["destination"], state.slots["origin"]
            name = state.slots["passenger_name"]
            keep = {k: state.slots.get(k) for k in ("passengers", "cabin")}
            state.slots = {"origin": origin, "destination": dest, "depart_date": return_date,
                           "passenger_name": name, **{k: v for k, v in keep.items() if v}}
            state.last_results = None
            state.intent = "search_flights"
            follow_up = self._search(state)
        else:
            state.intent = None
            state.slots = {}
            state.last_results = None
        return Action("booked", {"ref": booking.ref}, data={"booking": booking.__dict__, "follow_up": follow_up})
