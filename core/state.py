"""Dialogue state, intent schema and per-turn trace shared by every component."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# Required slots drive request_info; optional slots feed mixed-initiative suggestions.
INTENT_SCHEMA: dict[str, dict[str, list[str]]] = {
    "search_flights": {
        "required": ["origin", "destination", "depart_date"],
        "optional": ["return_date", "passengers", "cabin", "time_pref", "max_price", "direct_only"],
    },
    "book_flight": {"required": ["flight_choice", "passenger_name"], "optional": ["seat_pref", "bags"]},
    "modify_booking": {"required": ["booking_ref", "change_field", "new_value"], "optional": []},
    "cancel_booking": {"required": ["booking_ref"], "optional": ["reason"]},
    "list_bookings": {"required": [], "optional": ["time_range", "destination"]},
    "history_question": {"required": ["question"], "optional": ["time_range"]},
    "airport_info": {"required": ["airport", "topic"], "optional": ["terminal", "poi_name"]},
    "jetlag_plan": {
        "required": ["trip", "usual_bedtime", "usual_waketime"],
        "optional": ["days_ahead", "chronotype", "melatonin_ok"],
    },
    "affirm": {"required": [], "optional": []},
    "deny": {"required": [], "optional": []},
    "greeting": {"required": [], "optional": []},
    "goodbye": {"required": [], "optional": []},
    "thanks": {"required": [], "optional": []},
    "ask_capabilities": {"required": [], "optional": []},
    "out_of_domain": {"required": [], "optional": []},
}

# Intents whose completion changes the user's bookings: the DM must confirm first.
IRREVERSIBLE_INTENTS = {"book_flight", "modify_booking", "cancel_booking"}


@dataclass
class DialogueState:
    intent: str | None = None
    slots: dict[str, Any] = field(default_factory=dict)
    pending_confirmation: str | None = None  # intent awaiting affirm/deny
    queued_intents: list[dict[str, Any]] = field(default_factory=list)  # multi-intent backlog
    last_results: Any = None  # most recent tool output, e.g. flight options
    last_user_act: str | None = None  # intent of the latest user turn, incl. affirm/deny/greeting
    slot_errors: dict[str, str] = field(default_factory=dict)  # slot -> reason, e.g. "past_date"
    candidates: dict[str, list[str]] = field(default_factory=dict)  # ambiguous slot -> options
    raw_values: dict[str, Any] = field(default_factory=dict)  # what the user actually said
    last_booking_ref: str | None = None

    def missing_slots(self) -> list[str]:
        if not self.intent:
            return []
        required = INTENT_SCHEMA.get(self.intent, {}).get("required", [])
        return [s for s in required if self.slots.get(s) in (None, "")]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TurnTrace:
    """Everything that happened in one turn; feeds the debug panel and error analysis."""

    user_utterance: str
    segments: list[str] = field(default_factory=list)
    nlu: list[dict[str, Any]] = field(default_factory=list)
    state_before: dict[str, Any] = field(default_factory=dict)
    state_after: dict[str, Any] = field(default_factory=dict)
    action: str | None = None
    tool_result: Any = None
    reply: str = ""
    latency_s: float = 0.0
