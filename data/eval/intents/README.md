# Intent test data (v1)

- `test.jsonl`: 120 user messages, 8 per intent across 15 intents, hand-written on 2026-12-03 for the
  notebook 1 experiment. Mixed tone and length, some typos. This set is frozen; don't tune prompts on it.
- `pool.jsonl`: 15 more messages, one per intent, used only as few-shot examples. None of them appears
  in the test set (checked by `tests/test_intent_experiment.py`).
- `generated_candidates.jsonl` (when present): messages Qwen wrote via `python -m eval.generate_utterances`.
  They are not part of any test set until a person has reviewed them.

Labelling rules for borderline messages:
- "Thanks, bye!" is `goodbye`: it closes the conversation.
- "What time does my flight to Zurich leave?" is `list_bookings`: it asks about an existing booking.
- "Can you book hotels too?" is `ask_capabilities`: it asks what Roger can do.
- "Hi, how are you?" is `greeting`.
