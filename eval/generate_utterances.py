"""Notebook 1, "Data generation with LLMs": ask Qwen for new user messages per intent.

    python -m eval.generate_utterances --per-intent 10

Output goes to data/eval/intents/generated_candidates.jsonl. These are *candidates*: a person
reviews them before any join a test set, because grading Qwen on text Qwen wrote makes it look
better than it is. As the notebook advises, every output is parsed, validated and de-duplicated.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from core.llm import GenerationConfig, extract_json
from eval.intent_experiment import DATA_DIR, LABELS, load_jsonl

PROMPT = """You write realistic messages that travellers send to Roger, a flight assistant.
Write {n} different messages whose intent is "{label}" ({description}).
Vary the length, tone and wording: some short, some long, some casual with small typos, some formal.
Use different cities, dates and details. Do not number them.
Output only a JSON list of strings."""

SHORT_INTENTS = {"affirm", "deny", "greeting", "thanks", "goodbye"}


def normalise(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .!?")


def generate(llm: Any, per_intent: int, existing: set[str]) -> list[dict[str, Any]]:
    seen = set(existing)
    out = []
    config = GenerationConfig(max_new_tokens=600, temperature=0.9, top_p=0.95)
    for label, description in LABELS.items():
        messages = [{"role": "user", "content": PROMPT.format(n=per_intent, label=label, description=description)}]
        try:
            items = extract_json(llm.chat(messages, config))
        except ValueError:
            print(f"  {label}: output was not valid JSON, skipped")
            continue
        kept = 0
        for text in items if isinstance(items, list) else []:
            if not isinstance(text, str):
                continue
            min_words = 1 if label in SHORT_INTENTS else 2  # "Yes" and "Hi" are fine answers
            if not min_words <= len(text.split()) <= 40:
                continue
            key = normalise(text)
            if not key or key in seen:
                continue
            seen.add(key)
            out.append({"text": text.strip(), "label": label, "source": "qwen", "reviewed": False})
            kept += 1
        print(f"  {label}: kept {kept}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--per-intent", type=int, default=10)
    args = parser.parse_args()

    from core.llm import LLM

    existing = {normalise(r["text"]) for f in ("test.jsonl", "pool.jsonl") for r in load_jsonl(DATA_DIR / f)}
    rows = generate(LLM(), args.per_intent, existing)
    path = Path(DATA_DIR / "generated_candidates.jsonl")
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n")
    print(f"Wrote {len(rows)} candidates to {path}")


if __name__ == "__main__":
    main()
