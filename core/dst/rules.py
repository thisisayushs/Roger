"""Rule-based dialogue state tracker (notebook 2), extended with normalization,
corrections and disambiguation.

The NLU gives raw values; the DST turns them into canonical ones (IATA codes, dates,
integers) and records what could not be resolved, so the DM can ask about it.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from core.nlu import normalize as N
from core.state import INTENT_SCHEMA, DialogueState
from core.tools.airports import resolve_airport

FLIGHT_INTENTS = {"search_flights", "book_flight"}
SEARCH_SLOTS = set(INTENT_SCHEMA["search_flights"]["required"]) | set(INTENT_SCHEMA["search_flights"]["optional"])
DIALOGUE_ACTS = {"affirm", "deny", "greeting", "goodbye", "thanks", "ask_capabilities",
                 "out_of_domain", "parse_error"}
AIRPORT_SLOTS = ("origin", "destination")


def _flag(state: DialogueState, slot: str, reason: str) -> None:
    """Record a slot error; the newest error goes first so the DM asks about it next."""
    state.slot_errors.pop(slot, None)
    state.slot_errors = {slot: reason, **state.slot_errors}


class RuleDST:
    def __init__(self, today: date):
        self.today = today

    def update(self, state: DialogueState, nlu: dict[str, Any]) -> DialogueState:
        intent = nlu.get("intent")
        slots = dict(nlu.get("slots") or {})
        state.last_user_act = intent

        if state.candidates:
            used = self._resolve_candidates(state, slots)
            if used is not None:
                slots.pop(used, None)
                if not slots:
                    return state
        if intent in DIALOGUE_ACTS:
            return state

        if intent in FLIGHT_INTENTS:
            if state.intent not in FLIGHT_INTENTS:
                self._reset(state)
            changed = self._merge_flight_slots(state, slots)
            if intent == "book_flight" and not state.last_results:
                intent = "search_flights"  # "book me a flight to X" before any search
            if changed & SEARCH_SLOTS:
                # A new search constraint invalidates shown results and any pending booking.
                state.last_results = None
                state.slots.pop("flight_choice", None)
                intent = "search_flights"
            if changed:
                state.pending_confirmation = None
            state.intent = intent
            return state

        # Other task intents (implemented in later milestones): start a fresh task.
        self._reset(state)
        state.intent = intent
        state.slots.update(slots)
        return state

    # -- helpers -------------------------------------------------------------------------

    @staticmethod
    def _reset(state: DialogueState) -> None:
        state.slots = {}
        state.slot_errors = {}
        state.candidates = {}
        state.raw_values = {}
        state.last_results = None
        state.pending_confirmation = None

    def _merge_flight_slots(self, state: DialogueState, slots: dict[str, Any]) -> set[str]:
        """Normalize and merge; return the names of slots whose value changed."""
        changed: set[str] = set()
        for slot, raw in slots.items():
            state.raw_values[slot] = raw
            state.slot_errors.pop(slot, None)
            state.candidates.pop(slot, None)
            value, error, options = self._normalize(slot, raw, state)
            if options:
                state.candidates[slot] = options
                state.slots[slot] = None
                changed.add(slot)
                continue
            if error:
                _flag(state, slot, error)
                state.slots[slot] = None
                continue
            if state.slots.get(slot) != value:
                changed.add(slot)
            state.slots[slot] = value

        o, d = state.slots.get("origin"), state.slots.get("destination")
        if o and d and o == d:
            _flag(state, "destination", "same_as_origin")
            state.slots["destination"] = None
        dep, ret = state.slots.get("depart_date"), state.slots.get("return_date")
        if dep and ret and ret < dep:
            _flag(state, "return_date", "before_departure")
            state.slots["return_date"] = None
        return changed

    def _normalize(self, slot: str, raw: Any, state: DialogueState) -> tuple[Any, str | None, list[str] | None]:
        if slot in AIRPORT_SLOTS:
            codes = resolve_airport(str(raw))
            if not codes:
                return None, "unknown_airport", None
            if len(codes) > 1:
                return None, None, codes
            return codes[0], None, None
        if slot in {"depart_date", "return_date"}:
            n = N.normalize_date(raw, self.today)
        elif slot == "passengers":
            n = N.normalize_count(raw)
        elif slot == "cabin":
            n = N.normalize_choice(raw, N.CABINS)
        elif slot == "time_pref":
            n = N.normalize_choice(raw, N.TIME_PREFS)
        elif slot == "max_price":
            n = N.normalize_price(raw)
        elif slot == "direct_only":
            n = N.normalize_bool(raw)
        elif slot == "flight_choice":
            n = N.resolve_flight_choice(raw, state.last_results or [])
        elif slot == "passenger_name":
            name = " ".join(str(raw).split()).strip(" .,")
            n = N.Normalized(value=name.title() if name.islower() else name) if name else N.Normalized()
        else:
            n = N.Normalized(value=raw)
        return n.value, n.error, None

    def _resolve_candidates(self, state: DialogueState, slots: dict[str, Any]) -> str | None:
        """Answer to 'Malpensa or Linate?': match any value the user gave against the options.

        Returns the NLU slot whose value was used, or None.
        """
        slot, options = next(iter(state.candidates.items()))
        for key, raw in slots.items():
            codes = resolve_airport(str(raw))
            match = [c for c in codes if c in options]
            if len(match) == 1:
                state.slots[slot] = match[0]
                del state.candidates[slot]
                return key
            choice = N.resolve_flight_choice(raw, [{"flight_no": c, "depart_local": "", "total_price_eur": 0,
                                                    "duration_min": 0} for c in options])
            if choice.value is not None:
                state.slots[slot] = options[choice.value]
                del state.candidates[slot]
                return key
        return None
