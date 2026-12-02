# Roger

Roger is a flight assistant: a task-oriented dialogue system built for the Human-Machine Dialogue course (University of Trento) on the concepts in the [HMD-Lab notebooks](https://github.com/Simone-Alghisi/HMD-Lab/tree/master/notebooks).

With Roger, users can:

1. Find and book flights
2. Modify or cancel their bookings
3. Ask questions about their own flight history ("How many new cities did I visit last year?")
4. Ask about airports ("Where's the Lindt boutique at Zurich Airport?")
5. Get a sleep schedule for the days before a trip to reduce jet-lag

## Architecture

A modular pipeline on `Qwen/Qwen3-4B-Instruct-2507`:

```
user -> splitter -> NLU -> DST -> DM <-> tools -> NLG -> user
```

The LLM turns language into structure and back. The dialogue state, the policy and every database write stay in deterministic Python, and book, modify and cancel always need an explicit confirmation.

Each component has several variants, chosen in `experiments/configs/*.yaml`, and the evaluation harness compares them on frozen test sets.

## Layout

```
app/          HTTP API the web UI talks to
core/         llm wrapper, dialogue state, nlu/ dst/ dm/ nlg/ tools/
web/          web UI (React, TypeScript, Tailwind), see web/README.md
baselines/    end-to-end prompt and smolagents agents
data/         mock databases, airport guides, test sets
eval/         metrics, runners, user simulator
experiments/  configs and results
report/       course report sources
```

## Setup

```shell
conda create -n hmd python=3.11
conda activate hmd
pip install -r requirements.txt
hf auth login
```

For the web UI (needs Node 20.19+):

```shell
cd web
npm install
npm run dev
```
