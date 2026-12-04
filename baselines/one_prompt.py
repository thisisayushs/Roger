"""One-prompt Roger: the whole assistant in a single system prompt (notebook 1's OrderBot).

The flight list is pasted into the prompt like the OrderBot's menu, and the model does
everything else: understanding, deciding what to ask, and wording the reply. There is no
dialogue state, no database and no booking code; when it "books", the reference number is
made up by the model. That is deliberate: this is the baseline the modular pipeline has to
beat, and its weak spots (made-up facts, forgotten details) are what we measure.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol

from core.llm import build_chat

CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "baseline" / "flights.json"

SYSTEM_PROMPT = """You are Roger. You help one traveller find and book a flight from the list at the end of this message.
Today is {today}.

Your personality: talking to you should feel like texting a friend who always finds the good flights, not like talking to a customer service bot. You are easygoing, on it, and honest. Write the way people text: short, casual sentences, contractions, everyday words ("yep", "got it", "nice"). Never use corporate phrases like "I'd be happy to assist you". You can react to the trip in a few words, but get back to it straight away. At most one emoji or exclamation mark per message, often none. No headings or bullet lists except the flight lines.

How to help:
1. Find out where they're flying from, where to, and on which date. Ask for one missing detail at a time, and repeat back what you already know in passing (for example: "Milan to Zurich, nice. Which day?").
2. When you know the route and date, offer at most three matching flights, cheapest first. For each give the flight number, departure and arrival times, stops and price, then say which one you'd pick and why in one sentence.
3. When they pick a flight, ask for the passenger's full name.
4. Before booking, repeat the flight number, date, departure time, passenger name and price, and ask a clear yes-or-no question (for example: "Want me to book it?").
5. Only after a clear yes, confirm the booking and give a booking reference of 6 capital letters and digits.

Rules:
- Only offer flights from the list, with exactly the times and prices shown. Never invent flights. Being casual never means being vague about times, dates or prices.
- If nothing on the list matches, say so plainly and offer the closest flights on the list.
- If they ask about anything other than flights, say in one friendly sentence that you can only help with flights, and ask where they're headed.
- If they correct something, say "my bad" or similar, fix it and repeat the new detail. No long apologies.
- Keep each message to one to three short sentences, plus at most three flight lines.

Flights available:
{flights}"""

GREETING = "Hey, I'm Roger. Where are you off to?"
SUGGESTIONS = ["Milan to Zurich on Friday", "Venice to London, 11 December", "Something to New York before Christmas"]
_FLIGHT_NO = re.compile(r"\b([A-Z]{2})\s?(\d{2,4})\b")


class ChatModel(Protocol):
    def chat(self, messages: list[dict[str, str]], config: Any = None) -> str: ...


def load_catalog(path: str | Path = CATALOG_PATH) -> list[dict[str, Any]]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M")


def flight_line(f: dict[str, Any]) -> str:
    """One menu line per flight, in the order a traveller reads them."""
    dep = datetime.fromisoformat(f["departure"])
    arr = datetime.fromisoformat(f["arrival"])
    next_day = " (+1 day)" if arr.date() > dep.date() else ""
    stops = "direct" if not f["layovers"] else "1 stop in " + ", ".join(l["airport"]["city"] for l in f["layovers"])
    hours, minutes = divmod(f["durationMinutes"], 60)
    return (
        f"- {f['flightNumber']} ({f['airline']}) | {f['origin']['city']} ({f['origin']['code']}) to "
        f"{f['destination']['city']} ({f['destination']['code']}) | {dep:%a %d %b %Y} | "
        f"departs {_hhmm(f['departure'])}, arrives {_hhmm(f['arrival'])}{next_day} | {stops} | "
        f"{hours}h {minutes:02d}m | {f['cabin'].lower()} | {f['fare']['amount']:.2f} {f['fare']['currency']}"
    )


def build_system_prompt(catalog: list[dict[str, Any]], today: date) -> str:
    return SYSTEM_PROMPT.format(today=f"{today:%A %d %B %Y}", flights="\n".join(flight_line(f) for f in catalog))


def flights_mentioned(reply: str, catalog: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    """Flights the reply names by number, in the order mentioned, so the UI can show them as cards."""
    by_number = {f["flightNumber"].replace(" ", ""): f for f in catalog}
    found: list[dict[str, Any]] = []
    for m in _FLIGHT_NO.finditer(reply):
        f = by_number.get(m.group(1) + m.group(2))
        if f is not None and f not in found:
            found.append(f)
    return found[:limit]


@dataclass
class OnePromptRoger:
    """One conversation with the one-prompt baseline."""

    llm: ChatModel
    catalog: list[dict[str, Any]] = field(default_factory=load_catalog)
    today: date = field(default_factory=date.today)
    n_exchanges: int | None = None  # None keeps the whole conversation (it is short)

    def __post_init__(self) -> None:
        self.system = build_system_prompt(self.catalog, self.today)
        self.history: list[dict[str, str]] = [{"role": "assistant", "content": GREETING}]

    def respond(self, message: str) -> dict[str, Any]:
        messages = build_chat(self.system, self.history, message, self.n_exchanges)
        reply = self.llm.chat(messages).strip()
        self.history += [{"role": "user", "content": message}, {"role": "assistant", "content": reply}]
        return {"reply": reply, "flights": flights_mentioned(reply, self.catalog)}
