"""Roger's per-turn pipeline: NLU -> DST -> DM (+ tools) -> NLG, with a trace per turn."""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from core.dm.rules import RuleDM
from core.dst.rules import RuleDST
from core.nlg.llm import HybridNLG, TemplateNLG
from core.nlu.nlu import LLMNLU, NLUContext
from core.state import DialogueState, TurnTrace
from core.tools.bookings import BookingStore
from core.tools.flights import FlightSearch
from core.tools.mockdata import DEFAULT_DB, DEMO_USER, ensure_database

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "experiments" / "configs" / "default.yaml"


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text())


def _jsonable(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, date):
        return obj.isoformat()
    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        return _jsonable(vars(obj))
    return obj


@dataclass
class RogerSession:
    """One conversation. The LLM and database connection can be shared between sessions."""

    llm: Any
    config: dict[str, Any]
    db_path: str | Path = DEFAULT_DB
    today: date = field(default_factory=date.today)
    user_id: str = DEMO_USER

    def __post_init__(self) -> None:
        conn = sqlite3.connect(ensure_database(self.db_path), check_same_thread=False)
        self.flights = FlightSearch(conn, today=self.today)
        self.bookings = BookingStore(conn, self.user_id)
        nlu_cfg = self.config.get("nlu", {})
        self.nlu = LLMNLU(self.llm, prompting=nlu_cfg.get("prompting", "few_shot"),
                          k_shots=nlu_cfg.get("k_shots", 3), context=nlu_cfg.get("context", "last_system_turn"))
        if self.config.get("dst", "rules") != "rules":
            raise ValueError("only the rule-based DST is implemented so far")
        self.dst = RuleDST(self.today)
        if self.config.get("dm", "rules") != "rules":
            raise ValueError("only the rule-based DM is implemented so far")
        self.dm = RuleDM(self.flights, self.bookings)
        strategy = self.config.get("nlg", {}).get("strategy", "template")
        self.nlg = HybridNLG(self.llm) if strategy == "hybrid" else TemplateNLG()
        self.state = DialogueState()
        self.history: list[dict[str, str]] = []
        self.traces: list[TurnTrace] = []

    @property
    def last_system_turn(self) -> str | None:
        return next((m["content"] for m in reversed(self.history) if m["role"] == "assistant"), None)

    def turn(self, utterance: str) -> tuple[str, TurnTrace]:
        start = time.perf_counter()
        trace = TurnTrace(user_utterance=utterance, segments=[utterance],
                          state_before=_jsonable(self.state.to_dict()))
        ctx = NLUContext(current_intent=self.state.intent, last_system_turn=self.last_system_turn)
        nlu_out = self.nlu.parse(utterance, ctx)
        trace.nlu = [nlu_out]

        self.dst.update(self.state, nlu_out)
        action = self.dm.next_action(self.state)
        reply = self.nlg.render(action, self.state, utterance)

        trace.action = str(action)
        trace.tool_result = _jsonable(action.data)
        trace.state_after = _jsonable(self.state.to_dict())
        trace.reply = reply
        trace.latency_s = round(time.perf_counter() - start, 3)

        self.history += [{"role": "user", "content": utterance}, {"role": "assistant", "content": reply}]
        self.traces.append(trace)
        return reply, trace
