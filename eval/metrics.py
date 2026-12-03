"""Classification metrics and the paired bootstrap test (Jurafsky & Martin, SLP3, Logistic Regression ch.).

Kept dependency-free so the same code scores intents (notebook 1) and, later, DM actions (notebook 3).
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Sequence


def accuracy(gold: Sequence[str], pred: Sequence[str]) -> float:
    return sum(g == p for g, p in zip(gold, pred, strict=True)) / len(gold) if gold else 0.0


def per_class(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> dict[str, dict[str, float]]:
    """Precision, recall, F1 and support for each label (predictions outside `labels` count as errors)."""
    tp, fp, fn = Counter(), Counter(), Counter()
    for g, p in zip(gold, pred, strict=True):
        if g == p:
            tp[g] += 1
        else:
            fn[g] += 1
            fp[p] += 1
    out = {}
    for label in labels:
        prec = tp[label] / (tp[label] + fp[label]) if tp[label] + fp[label] else 0.0
        rec = tp[label] / (tp[label] + fn[label]) if tp[label] + fn[label] else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        out[label] = {"precision": prec, "recall": rec, "f1": f1, "support": tp[label] + fn[label]}
    return out


def macro_f1(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> float:
    scores = per_class(gold, pred, labels)
    return sum(s["f1"] for s in scores.values()) / len(labels) if labels else 0.0


def confusion_matrix(gold: Sequence[str], pred: Sequence[str], labels: Sequence[str]) -> dict[str, Counter]:
    """gold label -> Counter of predicted labels (including ones outside `labels`, e.g. 'invalid')."""
    matrix = {label: Counter() for label in labels}
    for g, p in zip(gold, pred, strict=True):
        matrix.setdefault(g, Counter())[p] += 1
    return matrix


def paired_bootstrap(
    gold: Sequence[str],
    pred_a: Sequence[str],
    pred_b: Sequence[str],
    metric: Callable[[Sequence[str], Sequence[str]], float] = accuracy,
    n_samples: int = 10_000,
    seed: int = 0,
) -> dict[str, float]:
    """Is system A really better than system B on this test set?

    Paired bootstrap as in SLP3 (after Berg-Kirkpatrick et al., 2012): resample the test set
    with replacement, and count how often A's advantage on a sample exceeds twice its
    advantage on the full set. That fraction is the p-value for "A is not better than B".
    """
    n = len(gold)
    rng = random.Random(seed)
    delta = metric(gold, pred_a) - metric(gold, pred_b)
    if delta <= 0:
        return {"delta": delta, "p_value": 1.0}  # A is not ahead on the test set: nothing to test
    exceed = 0
    for _ in range(n_samples):
        idx = [rng.randrange(n) for _ in range(n)]
        g = [gold[i] for i in idx]
        d = metric(g, [pred_a[i] for i in idx]) - metric(g, [pred_b[i] for i in idx])
        if d > 2 * delta:
            exceed += 1
    return {"delta": delta, "p_value": exceed / n_samples}
