"""Airport reference data and free-text resolution to IATA codes."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


@dataclass(frozen=True)
class Airport:
    iata: str
    name: str
    city: str
    country: str
    lat: float
    lon: float
    tz: str
    aliases: tuple[str, ...]


def _fold(text: str) -> str:
    """Lowercase, strip accents and punctuation so 'Zürich ' matches 'zurich'."""
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


@lru_cache(maxsize=1)
def load_airports(path: str | None = None) -> dict[str, Airport]:
    raw = json.loads(Path(path or DATA_DIR / "airports.json").read_text(encoding="utf-8"))
    return {a["iata"]: Airport(**{**a, "aliases": tuple(a["aliases"])}) for a in raw}


def get_airport(code: str) -> Airport | None:
    return load_airports().get(code.upper())


def resolve_airport(text: str | None) -> list[str]:
    """Map free text ('Milan', 'zurich airport', 'LHR') to candidate IATA codes.

    Returns [] when nothing matches and several codes when the city has more than
    one airport (the DM then asks the user to disambiguate).
    """
    if not text:
        return []
    airports = load_airports()
    raw = text.strip()
    if raw.upper() in airports and len(raw) == 3:
        return [raw.upper()]

    folded = _fold(raw)
    folded = re.sub(r"\b(airport|international|intl|the)\b", " ", folded)
    folded = re.sub(r"\s+", " ", folded).strip()
    if not folded:
        return []

    exact = [a.iata for a in airports.values() if folded in {_fold(x) for x in a.aliases}]
    if exact:
        # A specific airport name ('heathrow') beats a city alias ('london').
        specific = [c for c in exact if _fold(airports[c].city) != folded]
        return specific or exact

    # Fall back to whole-word containment, e.g. 'zurich kloten airport'.
    hits, specific = [], []
    for a in airports.values():
        matched = [al for al in a.aliases if re.search(rf"\b{re.escape(_fold(al))}\b", folded)]
        if matched:
            hits.append(a.iata)
            if any(_fold(al) != _fold(a.city) for al in matched):
                specific.append(a.iata)
    return specific or hits


def distance_km(a: Airport, b: Airport) -> float:
    """Great-circle distance between two airports."""
    r = 6371.0
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dp, dl = p2 - p1, math.radians(b.lon - a.lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))
