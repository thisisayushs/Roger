"""Notebook 1 experiment: intent classification with zero-, one- and few-shot prompts.

Run on the VM (GPU):
    python -m eval.intent_experiment                 # all variants, full test set
    python -m eval.intent_experiment --limit 20      # quick check

Writes predictions and scores to experiments/results/nb1_intents/ and a Markdown report
to experiments/reports/nb1_intent_prompting.md.

Variants (notebook 1, "Prompting" and "Classification with LLMs"):
- zero_shot:      label list with one-line descriptions, no examples
- one_shot:       + one example
- few_shot_5:     + five examples (five different intents)
- few_shot_15:    + one example per intent
- few_shot_wrong: the 15 examples with deliberately wrong labels, to measure how much the
                  model follows the examples over the task description (notebook 1's
                  "4+4? 6" demo, on our data)
The examples come from data/eval/intents/pool.jsonl, which never overlaps the test set.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from eval.metrics import accuracy, confusion_matrix, macro_f1, paired_bootstrap, per_class

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "eval" / "intents"
RESULTS_DIR = ROOT / "experiments" / "results" / "nb1_intents"
REPORT_PATH = ROOT / "experiments" / "reports" / "nb1_intent_prompting.md"

LABELS: dict[str, str] = {
    "search_flights": "wants to find flights, or gives details of a trip to search for",
    "book_flight": "picks one of the flights shown and wants to book it",
    "modify_booking": "wants to change an existing booking (date, time, cabin, name)",
    "cancel_booking": "wants to cancel an existing booking",
    "list_bookings": "asks which flights they have booked, or details of one",
    "history_question": "asks about their past flights (counts, places, spending)",
    "airport_info": "asks about shops, lounges, services or transport at an airport",
    "jetlag_plan": "wants help adjusting their sleep to avoid jet lag",
    "affirm": "says yes or agrees",
    "deny": "says no or disagrees",
    "greeting": "says hello",
    "goodbye": "ends the conversation",
    "thanks": "thanks the assistant",
    "ask_capabilities": "asks what the assistant can do",
    "out_of_domain": "anything unrelated to flights, bookings, airports or jet lag",
}

TASK_PROMPT = """You are a concise classifier for Roger, a flight assistant.
Classify the user's message with exactly one label from this list:
{labels}

Reply with only the label, in the form "Answer: <label>"."""

FEW_SHOT_5 = ["search_flights", "book_flight", "airport_info", "affirm", "out_of_domain"]
VARIANTS = ["zero_shot", "one_shot", "few_shot_5", "few_shot_15", "few_shot_wrong"]


class ChatModel(Protocol):
    def chat(self, messages: list[dict[str, str]], config: Any = None) -> str: ...


def load_jsonl(path: Path) -> list[dict[str, str]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def examples_for(variant: str, pool: list[dict[str, str]]) -> list[dict[str, str]]:
    by_label = {ex["label"]: ex for ex in pool}
    if variant == "zero_shot":
        return []
    if variant == "one_shot":
        return [by_label["search_flights"]]
    if variant == "few_shot_5":
        return [by_label[label] for label in FEW_SHOT_5]
    if variant == "few_shot_15":
        return list(pool)
    if variant == "few_shot_wrong":
        labels = [ex["label"] for ex in pool]
        rotated = labels[1:] + labels[:1]  # every example gets another intent's label
        return [{"text": ex["text"], "label": wrong} for ex, wrong in zip(pool, rotated)]
    raise ValueError(f"unknown variant {variant}")


def build_messages(text: str, examples: Sequence[dict[str, str]]) -> list[dict[str, str]]:
    """Notebook 1 style: task and examples in the system prompt, the input as the user turn."""
    system = TASK_PROMPT.format(labels="\n".join(f"- {k}: {v}" for k, v in LABELS.items()))
    if examples:
        shots = "\n".join(f'Text: "{ex["text"]}"\nAnswer: {ex["label"]}' for ex in examples)
        system += f"\n\nExample{'s' if len(examples) > 1 else ''}:\n{shots}"
    return [{"role": "system", "content": system}, {"role": "user", "content": f'Text: "{text}"\nAnswer:'}]


def parse_label(output: str) -> str:
    """Map the raw output to a label (notebook 1: normalize, then match), else 'invalid'."""
    cleaned = output.strip().lower()
    cleaned = re.sub(r"^\s*answer\s*:\s*", "", cleaned)
    token = re.split(r"[\s,.;:!\"'`]+", cleaned.strip())[0] if cleaned.strip() else ""
    if token in LABELS:
        return token
    found = [(cleaned.find(label), label) for label in LABELS if label in cleaned]
    return min(found)[1] if found else "invalid"


def run_variant(llm: ChatModel, variant: str, test: list[dict[str, str]], pool: list[dict[str, str]],
                config: Any = None) -> list[dict[str, Any]]:
    examples = examples_for(variant, pool)
    rows = []
    for ex in test:
        start = time.perf_counter()
        raw = llm.chat(build_messages(ex["text"], examples), config)
        rows.append({"text": ex["text"], "gold": ex["label"], "raw": raw, "pred": parse_label(raw),
                     "latency_s": round(time.perf_counter() - start, 3)})
    return rows


def score(rows: list[dict[str, Any]]) -> dict[str, Any]:
    gold = [r["gold"] for r in rows]
    pred = [r["pred"] for r in rows]
    labels = list(LABELS)
    return {
        "n": len(rows),
        "accuracy": accuracy(gold, pred),
        "macro_f1": macro_f1(gold, pred, labels),
        "invalid": sum(p == "invalid" for p in pred),
        "per_class": per_class(gold, pred, labels),
        "confusion": {g: dict(c) for g, c in confusion_matrix(gold, pred, labels).items()},
        "mean_latency_s": sum(r["latency_s"] for r in rows) / len(rows) if rows else 0.0,
    }


def compare(results: dict[str, list[dict[str, Any]]], baseline: str = "zero_shot") -> dict[str, dict[str, float]]:
    """Paired bootstrap of every variant against the baseline, on accuracy and macro-F1."""
    gold = [r["gold"] for r in results[baseline]]
    base = [r["pred"] for r in results[baseline]]
    labels = list(LABELS)
    out = {}
    for name, rows in results.items():
        if name == baseline:
            continue
        pred = [r["pred"] for r in rows]
        acc = paired_bootstrap(gold, pred, base)
        f1 = paired_bootstrap(gold, pred, base, metric=lambda g, p: macro_f1(g, p, labels))
        out[name] = {"delta_acc": acc["delta"], "p_acc": acc["p_value"],
                     "delta_f1": f1["delta"], "p_f1": f1["p_value"]}
    return out


def render_report(scores: dict[str, dict[str, Any]], comparisons: dict[str, dict[str, float]],
                  meta: dict[str, Any]) -> str:
    lines = [
        "# Notebook 1: intent classification, zero- vs one- vs few-shot",
        "",
        f"Model `{meta['model']}`, {meta['n']} hand-written test utterances over {len(LABELS)} intents "
        f"(`data/eval/intents/test.jsonl`), greedy decoding. Run {meta['timestamp']}.",
        "",
        "| Variant | Accuracy | Macro-F1 | Invalid outputs | Mean latency (s) |",
        "|---|---|---|---|---|",
    ]
    for name, s in scores.items():
        lines.append(f"| {name} | {s['accuracy']:.3f} | {s['macro_f1']:.3f} | {s['invalid']} | {s['mean_latency_s']:.2f} |")
    lines += ["", "**Against zero-shot** (paired bootstrap, 10,000 samples; p < 0.05 means the gain is unlikely to be luck):", "",
              "| Variant | Δ accuracy | p | Δ macro-F1 | p |", "|---|---|---|---|---|"]
    for name, c in comparisons.items():
        lines.append(f"| {name} | {c['delta_acc']:+.3f} | {c['p_acc']:.4f} | {c['delta_f1']:+.3f} | {c['p_f1']:.4f} |")
    lines += ["", "**F1 per intent:**", "", "| Intent | " + " | ".join(scores) + " |",
              "|---|" + "---|" * len(scores)]
    for label in LABELS:
        lines.append(f"| {label} | " + " | ".join(f"{s['per_class'][label]['f1']:.2f}" for s in scores.values()) + " |")
    best = max(scores, key=lambda k: scores[k]["macro_f1"])
    lines += ["", f"**Most frequent confusions ({best}):**", ""]
    errors = [(n, g, p) for g, row in scores[best]["confusion"].items() for p, n in row.items() if p != g]
    for n, g, p in sorted(errors, reverse=True)[:8] or [(0, "-", "-")]:
        lines.append(f"- {g} → {p}: {n}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--variants", nargs="+", default=VARIANTS, choices=VARIANTS)
    parser.add_argument("--limit", type=int, default=None, help="use only the first N test utterances")
    parser.add_argument("--model", default=None, help="Hugging Face model id (default: the course's Qwen)")
    args = parser.parse_args()

    from core.llm import LLM, GenerationConfig

    llm = LLM(model_name=args.model) if args.model else LLM()
    config = GenerationConfig(max_new_tokens=16)
    test = load_jsonl(DATA_DIR / "test.jsonl")[: args.limit]
    pool = load_jsonl(DATA_DIR / "pool.jsonl")

    results = {}
    for variant in args.variants:
        print(f"Running {variant} on {len(test)} utterances...")
        results[variant] = run_variant(llm, variant, test, pool, config)
    scores = {name: score(rows) for name, rows in results.items()}
    comparisons = compare(results) if "zero_shot" in results else {}

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = RESULTS_DIR / stamp
    run_dir.mkdir(parents=True, exist_ok=True)
    for name, rows in results.items():
        (run_dir / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    meta = {"model": llm.model_name, "n": len(test), "timestamp": stamp}
    (run_dir / "summary.json").write_text(json.dumps({"meta": meta, "scores": scores, "comparisons": comparisons}, indent=1))
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(render_report(scores, comparisons, meta))
    for name, s in scores.items():
        print(f"{name:15s} acc={s['accuracy']:.3f} macroF1={s['macro_f1']:.3f} invalid={s['invalid']}")
    print(f"Report: {REPORT_PATH.relative_to(ROOT)}  Raw outputs: {run_dir.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
