from eval import intent_experiment as X
from eval.metrics import accuracy, macro_f1, paired_bootstrap, per_class

TEST = X.load_jsonl(X.DATA_DIR / "test.jsonl")
POOL = X.load_jsonl(X.DATA_DIR / "pool.jsonl")


def test_dataset_is_balanced_and_does_not_leak():
    labels = [r["label"] for r in TEST]
    assert set(labels) == set(X.LABELS) and len(set(labels.count(l) for l in X.LABELS)) == 1
    assert {r["label"] for r in POOL} == set(X.LABELS)
    assert not {r["text"].lower() for r in TEST} & {r["text"].lower() for r in POOL}


def test_parse_label_normalises_like_the_notebook():
    assert X.parse_label("Answer: book_flight") == "book_flight"
    assert X.parse_label("  Search_Flights.") == "search_flights"
    assert X.parse_label("I think this is out_of_domain") == "out_of_domain"
    assert X.parse_label("no idea") == "invalid"


def test_variants_build_the_right_number_of_examples():
    counts = {v: len(X.examples_for(v, POOL)) for v in X.VARIANTS}
    assert counts == {"zero_shot": 0, "one_shot": 1, "few_shot_5": 5, "few_shot_15": 15, "few_shot_wrong": 15}
    wrong = X.examples_for("few_shot_wrong", POOL)
    assert all(w["label"] != p["label"] for w, p in zip(wrong, POOL))
    msgs = X.build_messages("hello", X.examples_for("one_shot", POOL))
    assert "Example:" in msgs[0]["content"] and msgs[1]["content"] == 'Text: "hello"\nAnswer:'


def test_metrics_on_a_small_case():
    gold = ["a", "a", "b", "b"]
    pred = ["a", "b", "b", "invalid"]
    assert accuracy(gold, pred) == 0.5
    pc = per_class(gold, pred, ["a", "b"])
    assert pc["a"]["precision"] == 1.0 and pc["a"]["recall"] == 0.5
    assert abs(macro_f1(gold, pred, ["a", "b"]) - (2 / 3 + 0.5) / 2) < 1e-9


def test_bootstrap_separates_a_real_gain_from_noise():
    gold = ["x"] * 100
    better = ["x"] * 90 + ["y"] * 10
    worse = ["x"] * 50 + ["y"] * 50
    assert paired_bootstrap(gold, better, worse, n_samples=2000)["p_value"] < 0.01
    same = paired_bootstrap(gold, better, better, n_samples=2000)
    assert same["delta"] == 0 and same["p_value"] > 0.5


def test_end_to_end_with_a_stub_model():
    class Oracle:  # answers with the gold label, so the pipeline should score 1.0
        gold = {r["text"]: r["label"] for r in TEST}

        def chat(self, messages, config=None):
            text = messages[-1]["content"].split('"')[1]
            return f"Answer: {self.gold[text]}"

    rows = X.run_variant(Oracle(), "few_shot_5", TEST, POOL)
    s = X.score(rows)
    assert s["accuracy"] == 1.0 and s["macro_f1"] == 1.0 and s["invalid"] == 0
    report = X.render_report({"zero_shot": s, "few_shot_5": s},
                             X.compare({"zero_shot": rows, "few_shot_5": rows}), {"model": "stub", "n": 120, "timestamp": "t"})
    assert "| few_shot_5 | 1.000 | 1.000 | 0 |" in report
