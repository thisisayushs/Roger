"""Thin wrapper around the course's Qwen model with on-disk caching and JSON helpers.

Every experiment re-scores cached generations instead of regenerating them, which
keeps us inside the 50 GPU-hour Azure budget.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_MODEL = "Qwen/Qwen3-4B-Instruct-2507"


@dataclass
class GenerationConfig:
    max_new_tokens: int = 512
    temperature: float = 0.0  # greedy by default so experiments are reproducible
    top_p: float = 1.0

    def as_kwargs(self) -> dict[str, Any]:
        if self.temperature <= 0:
            return {"max_new_tokens": self.max_new_tokens, "do_sample": False}
        return {
            "max_new_tokens": self.max_new_tokens,
            "do_sample": True,
            "temperature": self.temperature,
            "top_p": self.top_p,
        }


class GenerationCache:
    """SQLite cache keyed by (model, messages, generation params)."""

    def __init__(self, path: str | Path = ".cache/llm.sqlite"):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.execute("CREATE TABLE IF NOT EXISTS gen (key TEXT PRIMARY KEY, output TEXT)")

    @staticmethod
    def key(model: str, messages: list[dict], params: dict) -> str:
        blob = json.dumps([model, messages, params], sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()

    def get(self, key: str) -> str | None:
        row = self._db.execute("SELECT output FROM gen WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def put(self, key: str, output: str) -> None:
        self._db.execute("INSERT OR REPLACE INTO gen VALUES (?, ?)", (key, output))
        self._db.commit()


@dataclass
class LLM:
    model_name: str = DEFAULT_MODEL
    device: str | None = None
    cache: GenerationCache | None = field(default_factory=GenerationCache)
    default_config: GenerationConfig = field(default_factory=GenerationConfig)

    def __post_init__(self) -> None:
        self._model = None
        self._tokenizer = None

    def _load(self) -> None:
        if self._model is not None:
            return
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        device = self.device or ("cuda:0" if torch.cuda.is_available() else "cpu")
        self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        self._model = AutoModelForCausalLM.from_pretrained(
            self.model_name, dtype="auto", device_map=device, trust_remote_code=True
        )

    def chat(self, messages: list[dict[str, str]], config: GenerationConfig | None = None) -> str:
        """Generate a reply for a list of chat messages (system/user/assistant)."""
        config = config or self.default_config
        params = config.as_kwargs()
        key = GenerationCache.key(self.model_name, messages, params)
        if self.cache and (hit := self.cache.get(key)) is not None:
            return hit

        self._load()
        import torch

        text = self._tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        inputs = self._tokenizer([text], return_tensors="pt").to(self._model.device)
        with torch.no_grad():
            out = self._model.generate(**inputs, **params).cpu()
        new_tokens = out[0][len(inputs.input_ids[0]) :].tolist()
        reply = self._tokenizer.decode(new_tokens, skip_special_tokens=True).strip()

        if self.cache:
            self.cache.put(key, reply)
        return reply

    def chat_json(
        self,
        messages: list[dict[str, str]],
        config: GenerationConfig | None = None,
        retries: int = 2,
    ) -> Any:
        """Generate and parse JSON, asking the model to repair invalid output.

        Raises ValueError after `retries` failed repairs, so the DM can fall back.
        """
        reply = self.chat(messages, config)
        for attempt in range(retries + 1):
            try:
                return extract_json(reply)
            except ValueError as err:
                if attempt == retries:
                    raise
                repair = messages + [
                    {"role": "assistant", "content": reply},
                    {
                        "role": "user",
                        "content": f"That was not valid JSON ({err}). "
                        "Reply again with only the corrected JSON.",
                    },
                ]
                reply = self.chat(repair, config)
        raise AssertionError("unreachable")


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> Any:
    """Parse the first JSON object or array in `text`, tolerating code fences."""
    fenced = _FENCE.search(text)
    candidate = fenced.group(1) if fenced else text
    start = min((i for i in (candidate.find("{"), candidate.find("[")) if i != -1), default=-1)
    if start == -1:
        raise ValueError("no JSON object found")
    try:
        obj, _ = json.JSONDecoder().raw_decode(candidate[start:])
    except json.JSONDecodeError as err:
        raise ValueError(str(err)) from err
    return obj
