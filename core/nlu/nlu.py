"""LLM-based NLU: utterance (+ context) -> {"intent": ..., "slots": {...}} (notebook 2)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

from core.nlu import prompts
from core.state import INTENT_SCHEMA


class ChatModel(Protocol):
    def chat_json(self, messages: list[dict[str, str]], config: Any = None, retries: int = 2) -> Any: ...


@dataclass
class NLUContext:
    current_intent: str | None = None
    last_system_turn: str | None = None


def _format_intents() -> str:
    return "\n".join(f"- {name}: {desc}" for name, desc in prompts.INTENT_DESCRIPTIONS.items())


def _format_slots() -> str:
    lines = []
    for intent, slots in prompts.SLOT_DESCRIPTIONS.items():
        lines.append(f"{intent}:")
        lines.extend(f"  - {slot}: {desc}" for slot, desc in slots.items())
    return "\n".join(lines)


def _user_block(utterance: str, ctx: NLUContext, context_mode: str) -> str:
    parts = []
    if context_mode != "utterance":
        parts.append(f"Current intent: {ctx.current_intent or 'none'}")
        parts.append(f"Assistant's last turn: {ctx.last_system_turn or '(start of conversation)'}")
    parts.append(f"User: {utterance}")
    return "\n".join(parts)


class LLMNLU:
    """Zero-shot or few-shot prompted NLU. Variants are chosen by the `nlu` config block."""

    def __init__(self, llm: ChatModel, prompting: str = "few_shot", k_shots: int = 3,
                 context: str = "last_system_turn"):
        if prompting not in {"zero_shot", "few_shot"}:
            raise ValueError(f"unsupported NLU prompting variant: {prompting}")
        self.llm = llm
        self.prompting = prompting
        self.k_shots = k_shots
        self.context = context
        self.system = prompts.SYSTEM_PROMPT.format(intents=_format_intents(), slots=_format_slots())

    def build_messages(self, utterance: str, ctx: NLUContext) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": self.system}]
        if self.prompting == "few_shot":
            for ex in prompts.FEW_SHOT_EXAMPLES[: self.k_shots]:
                ex_ctx = NLUContext(**ex["context"])
                messages.append({"role": "user", "content": _user_block(ex["user"], ex_ctx, self.context)})
                messages.append({"role": "assistant", "content": json.dumps(ex["output"])})
        messages.append({"role": "user", "content": _user_block(utterance, ctx, self.context)})
        return messages

    def parse(self, utterance: str, ctx: NLUContext) -> dict[str, Any]:
        try:
            raw = self.llm.chat_json(self.build_messages(utterance, ctx))
        except ValueError:
            return {"intent": "parse_error", "slots": {}}
        return validate_nlu_output(raw)


def validate_nlu_output(raw: Any) -> dict[str, Any]:
    """Keep only known intents and slots; drop nulls and 'null' strings (notebook 2's clean step)."""
    if not isinstance(raw, dict):
        return {"intent": "parse_error", "slots": {}}
    intent = raw.get("intent")
    if intent not in INTENT_SCHEMA:
        intent = "out_of_domain"
    allowed = set(INTENT_SCHEMA[intent]["required"]) | set(INTENT_SCHEMA[intent]["optional"])
    # Flight intents share slots: a search refinement may arrive tagged as book_flight and vice versa.
    if intent in {"search_flights", "book_flight"}:
        allowed |= set(INTENT_SCHEMA["search_flights"]["required"]) | set(INTENT_SCHEMA["search_flights"]["optional"])
        allowed |= set(INTENT_SCHEMA["book_flight"]["required"]) | set(INTENT_SCHEMA["book_flight"]["optional"])
    slots = raw.get("slots") or {}
    if not isinstance(slots, dict):
        slots = {}
    clean = {}
    for k, v in slots.items():
        if k not in allowed or v is None:
            continue
        if isinstance(v, str) and v.strip().lower() in {"", "null", "none", "n/a"}:
            continue
        clean[k] = v
    return {"intent": intent, "slots": clean}
