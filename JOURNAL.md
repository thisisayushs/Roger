# Journal

## 2026-12-03: Notebook 1 (Introduction)

**What the notebook teaches.** Zero-, one- and few-shot prompting; using the LLM as a classifier
(fixed labels, short answer, normalise the output, check on held-out data); generating synthetic data
as JSON and validating it; and an end-to-end "OrderBot" whose whole behaviour lives in one system prompt.
Extra reading: Jurafsky & Martin, *Speech and Language Processing* (Introduction, pp. 28–31, on prompting;
Logistic Regression, pp. 121–128, on precision/recall/F1 and the paired bootstrap test). Deibel &
Evanhoe, *Conversations with Things*, ch. 3 (personality) and ch. 4 (prompts and confirmations).

**What we noticed in the course code.**
- `prepare_text` keeps `messages[-n_exchanges * 2:]`, so after two exchanges the system prompt (the
  bot's instructions and menu) silently drops out of the context.
- `main.py` stores the model's replies with role `system` instead of `assistant`.
- The few-shot demo uses deliberately wrong examples ("4+4? 6") and the model copies the error: examples
  steer the answer, sometimes more than the instructions do.

**What we built.**
- `core/llm.py`: `build_chat()` always keeps the system prompt first, stores replies as `assistant`, and
  trims only whole exchanges. The model wrapper caches every generation (SQLite) and serialises GPU use
  so the web server can share one model.
- `docs/persona.md`: Roger's personality, worked through the six-step framework of *Conversations with
  Things* ch. 3: the friend who always finds the good flights; easygoing, on it, honest; texting tone;
  explicit confirmation before anything that costs money; at most three options at a time (ch. 4,
  "Limit Lists").
- `baselines/one_prompt.py`: the OrderBot idea applied to Roger. One system prompt holds the persona, the
  booking steps and a "menu" of 17 flights (`data/baseline/flights.json`, Dec 11–27 2026). It has no
  database or state: when it "books", the model invents the reference. This is deliberately the
  **baseline** the modular pipeline must beat.
- `app/server.py`: `POST /api/chat` for the web UI, as in `web/README.md`. Flight cards are the catalog
  flights whose numbers appear in Roger's reply.
- `eval/intent_experiment.py`: intent classification over 15 intents with five prompt variants
  (zero-shot, one-shot, 5-shot, 15-shot, and 15-shot with wrong labels). It reports accuracy, macro-F1,
  F1 per intent, the confusion matrix and the paired bootstrap against zero-shot.
- `data/eval/intents/`: 120 hand-written test messages (8 per intent) plus a separate pool of 15
  few-shot examples. `eval/generate_utterances.py` asks Qwen for more candidates, which are reviewed
  before use.

**Decisions.**
- We report macro-F1 next to accuracy, because some intents matter more than their frequency suggests
  (`cancel_booking` must never be confused with `affirm`).
- Significance by paired bootstrap (10,000 samples), because 120 test messages is small and a few points
  of difference can be luck.
- Few-shot examples come from a separate pool, never from the test set.
- Persona revised the same day on Ayush's feedback: Roger should feel like texting a friend, not a
  generic flight assistant. The first draft (an "experienced airline ticket agent": straightforward,
  calm, precise) became "the friend who always finds the good flights", with a casual texting tone and
  a bit more personality. Being casual never relaxes accuracy on times, dates and prices, or the yes/no
  confirmation before booking. The baseline prompt and greeting were updated to match.

**Results.** Pending: the experiment and the baseline need a run on the Azure VM.
