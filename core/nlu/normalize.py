"""Turn raw slot text from the NLU into canonical values, in plain Python.

The NLU copies what the user said ("next Friday", "Milan", "two of us"); these
functions do the arithmetic the LLM is bad at. The alternative, asking the LLM for
ISO dates and IATA codes directly, is an experiment variant (normalization: llm).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import dateparser

WORD_NUMBERS = {
    "one": 1, "a": 1, "an": 1, "single": 1, "just me": 1, "myself": 1, "alone": 1,
    "two": 2, "couple": 2, "pair": 2, "both": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9,
}
ORDINALS = {
    "first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "fourth": 4, "4th": 4,
    "fifth": 5, "5th": 5, "last": -1, "cheapest": "cheapest", "earliest": "earliest",
    "latest": "latest", "fastest": "fastest", "shortest": "fastest",
}
CABINS = {
    "economy": "economy", "eco": "economy", "coach": "economy", "standard": "economy",
    "premium": "premium", "premium economy": "premium",
    "business": "business", "business class": "business", "first": "business", "first class": "business",
}
TIME_PREFS = {
    "morning": "morning", "early": "morning", "am": "morning",
    "afternoon": "afternoon", "midday": "afternoon", "noon": "afternoon",
    "evening": "evening", "night": "evening", "late": "evening", "pm": "evening",
}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass
class Normalized:
    value: Any = None
    error: str | None = None  # machine-readable reason, e.g. "past_date", "unparsable"


def normalize_date(text: Any, today: date) -> Normalized:
    """'next Friday', 'on the 18th', '2026-12-18', 'tomorrow' -> a future date."""
    if text is None or str(text).strip() == "":
        return Normalized()
    if isinstance(text, date):
        d = text
    else:
        raw = str(text).strip().lower()
        raw = re.sub(r"\b(on|the|this coming)\b", " ", raw).strip()
        d = _weekday_date(raw, today)
        if d is None:
            parsed = dateparser.parse(
                raw,
                settings={
                    "PREFER_DATES_FROM": "future",
                    "RELATIVE_BASE": datetime.combine(today, datetime.min.time()),
                    "DATE_ORDER": "DMY",
                },
            )
            if parsed is None:
                return Normalized(error="unparsable")
            d = parsed.date()
    if d < today:
        return Normalized(value=d, error="past_date")
    if d > today + timedelta(days=330):
        return Normalized(value=d, error="too_far")
    return Normalized(value=d)


def _weekday_date(raw: str, today: date) -> date | None:
    """Handle 'friday', 'next friday', 'this friday' consistently (dateparser is ambiguous)."""
    m = re.fullmatch(r"(next |this )?(" + "|".join(WEEKDAYS) + r")", raw)
    if not m:
        return None
    target = WEEKDAYS.index(m.group(2))
    ahead = (target - today.weekday()) % 7
    if ahead == 0:
        ahead = 7
    if m.group(1) == "next " and ahead < 7 and (today + timedelta(days=ahead)).isocalendar()[1] == today.isocalendar()[1]:
        ahead += 7  # "next Friday" said on a Monday means the Friday of next week
    return today + timedelta(days=ahead)


def normalize_count(text: Any) -> Normalized:
    if text is None or str(text).strip() == "":
        return Normalized()
    if isinstance(text, int):
        n = text
    else:
        raw = str(text).strip().lower()
        m = re.search(r"\d+", raw)
        if m:
            n = int(m.group())
        else:
            n = next((v for k, v in WORD_NUMBERS.items() if re.search(rf"\b{k}\b", raw)), None)
            if n is None:
                return Normalized(error="unparsable")
    if not 1 <= n <= 9:
        return Normalized(value=n, error="out_of_range")
    return Normalized(value=n)


def normalize_choice(text: Any, table: dict[str, str]) -> Normalized:
    if text is None or str(text).strip() == "":
        return Normalized()
    raw = str(text).strip().lower()
    if raw in table:
        return Normalized(value=table[raw])
    for key in sorted(table, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", raw):
            return Normalized(value=table[key])
    return Normalized(error="unparsable")


def normalize_price(text: Any) -> Normalized:
    if text is None or str(text).strip() == "":
        return Normalized()
    m = re.search(r"\d+(?:[.,]\d+)?", str(text))
    if not m:
        return Normalized(error="unparsable")
    return Normalized(value=float(m.group().replace(",", ".")))


def normalize_bool(text: Any) -> Normalized:
    if text is None or text == "":
        return Normalized()
    if isinstance(text, bool):
        return Normalized(value=text)
    raw = str(text).strip().lower()
    if raw in {"true", "yes", "direct", "nonstop", "non-stop", "y"}:
        return Normalized(value=True)
    if raw in {"false", "no", "n", "any"}:
        return Normalized(value=False)
    return Normalized(error="unparsable")


def resolve_flight_choice(text: Any, options: list[dict]) -> Normalized:
    """Map 'the second one', 'LG1294', 'the 10:20 one', 'cheapest' to an index in `options`."""
    if text is None or str(text).strip() == "" or not options:
        return Normalized()
    raw = str(text).strip().lower()

    for i, opt in enumerate(options):  # flight number
        if opt["flight_no"].lower() in raw.replace(" ", ""):
            return Normalized(value=i)

    m = re.search(r"\b(\d{1,2})[:.h](\d{2})\b", raw)  # departure time
    if m:
        hhmm = f"{int(m.group(1)):02d}:{m.group(2)}"
        for i, opt in enumerate(options):
            if opt["depart_local"][11:16] == hhmm:
                return Normalized(value=i)
        return Normalized(error="no_match")

    for word, val in ORDINALS.items():
        if re.search(rf"\b{word}\b", raw):
            if val == "cheapest":
                return Normalized(value=min(range(len(options)), key=lambda i: options[i]["total_price_eur"]))
            if val == "earliest":
                return Normalized(value=min(range(len(options)), key=lambda i: options[i]["depart_local"]))
            if val == "latest":
                return Normalized(value=max(range(len(options)), key=lambda i: options[i]["depart_local"]))
            if val == "fastest":
                return Normalized(value=min(range(len(options)), key=lambda i: options[i]["duration_min"]))
            idx = val - 1 if val > 0 else len(options) - 1
            return Normalized(value=idx) if idx < len(options) else Normalized(error="no_match")

    m = re.fullmatch(r"(?:option |number |#)?(\d)", raw)
    if m and 1 <= int(m.group(1)) <= len(options):
        return Normalized(value=int(m.group(1)) - 1)
    return Normalized(error="no_match")
