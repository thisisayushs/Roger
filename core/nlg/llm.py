"""Hybrid NLG: the LLM rewords the template reply, and a fact check guards the result.

Every number, time, flight number, IATA code and booking reference in the template must
survive in the LLM's version; if any is missing or a new one appears, the template is used
instead. This is the "slot error rate" idea from the evaluation plan turned into a guard.
"""

from __future__ import annotations

import re
from typing import Any, Protocol

from core.dm.rules import Action
from core.nlg import templates
from core.state import DialogueState

SYSTEM_PROMPT = """You are Roger, a friendly flight assistant.
Rewrite the assistant reply below so it sounds natural, warm and concise.
Rules:
- Keep every fact exactly: times, dates, prices, flight numbers, airport codes, names and booking references.
- Do not add facts, offers or questions that are not in the reply.
- Keep numbered flight lists as lists, one flight per line.
- Keep it short: at most 60 words plus any list.
Output only the rewritten reply."""

# Actions whose wording matters less than their exact content: keep the template.
TEMPLATE_ONLY = {"present_results", "confirmation", "booked"}

_FACT = re.compile(
    r"\b[A-Z]{2}\d{3,4}\b"          # flight numbers
    r"|\b[A-Z0-9]{6}\b"             # booking references
    r"|\b[A-Z]{3}\b"                # IATA codes
    r"|\b\d{1,2}:\d{2}\b"           # times
    r"|\d[\d,]*(?:\.\d+)?"          # numbers and prices
)


class ChatModel(Protocol):
    def chat(self, messages: list[dict[str, str]], config: Any = None) -> str: ...


def facts(text: str) -> set[str]:
    return {m.group().replace(",", "") for m in _FACT.finditer(text)}


def facts_preserved(template: str, candidate: str) -> bool:
    return facts(template) == facts(candidate)


class TemplateNLG:
    def render(self, action: Action, state: DialogueState, user_utterance: str = "") -> str:
        return templates.render(action, state)


class HybridNLG:
    def __init__(self, llm: ChatModel, template_only: set[str] = TEMPLATE_ONLY):
        self.llm = llm
        self.template_only = template_only
        self.last_used_template = False  # exposed in the trace for the evaluation

    def render(self, action: Action, state: DialogueState, user_utterance: str = "") -> str:
        base = templates.render(action, state)
        if action.name in self.template_only:
            self.last_used_template = True
            return base
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"User said: {user_utterance}\nAssistant reply: {base}"},
        ]
        try:
            candidate = self.llm.chat(messages).strip()
        except Exception:  # the model being down must not break the dialogue
            candidate = ""
        ok = bool(candidate) and facts_preserved(base, candidate)
        self.last_used_template = not ok
        return candidate if ok else base
