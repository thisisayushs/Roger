from datetime import date

from fastapi.testclient import TestClient

from app.server import create_app
from baselines.one_prompt import OnePromptRoger, build_system_prompt, flight_line, flights_mentioned, load_catalog

CATALOG = load_catalog()


class EchoLLM:
    """Records what it was sent and answers with a fixed reply."""

    def __init__(self, reply="I have MR 1362 at 08:40 and LG 1359 at 16:30. Which one?"):
        self.reply = reply
        self.calls = []

    def chat(self, messages, config=None):
        self.calls.append(messages)
        return self.reply


def test_catalog_matches_the_ui_contract():
    keys = {"id", "airline", "flightNumber", "aircraft", "origin", "destination", "departure", "arrival",
            "durationMinutes", "layovers", "fare", "cabin"}
    assert CATALOG and all(keys <= set(f) for f in CATALOG)
    assert len({f["id"] for f in CATALOG}) == len(CATALOG)


def test_menu_lines_carry_the_facts_the_model_must_repeat():
    line = flight_line(next(f for f in CATALOG if f["flightNumber"] == "MR 1362"))
    assert "MR 1362" in line and "MXP" in line and "ZRH" in line and "08:40" in line and "66.42 EUR" in line
    prompt = build_system_prompt(CATALOG, date(2026, 12, 3))
    assert "Thursday 03 December 2026" in prompt and prompt.count("\n- ") >= len(CATALOG)


def test_cards_are_the_flights_the_reply_names():
    found = flights_mentioned("Try MR1362 or LG 1359, or XX 9999 which doesn't exist.", CATALOG)
    assert [f["flightNumber"] for f in found] == ["MR 1362", "LG 1359"]


def test_whole_conversation_and_system_prompt_reach_the_model():
    llm = EchoLLM()
    roger = OnePromptRoger(llm=llm, catalog=CATALOG, today=date(2026, 12, 3))
    for msg in ["hi", "Milan to Zurich", "Friday", "the first", "Alex Rossi", "yes"]:
        roger.respond(msg)
    last = llm.calls[-1]
    assert last[0]["role"] == "system" and "Flights available" in last[0]["content"]
    assert [m["role"] for m in last[1:3]] == ["assistant", "user"]  # greeting, then the user
    assert last[-1] == {"role": "user", "content": "yes"}


def test_chat_endpoint_keeps_sessions_apart():
    client = TestClient(create_app(lambda: OnePromptRoger(llm=EchoLLM(), catalog=CATALOG, today=date(2026, 12, 3))))
    first = client.post("/api/chat", json={"message": "Milan to Zurich on Friday"}).json()
    assert first["sessionId"] and first["suggestions"]
    assert [f["flightNumber"] for f in first["flights"]] == ["MR 1362", "LG 1359"]
    again = client.post("/api/chat", json={"sessionId": first["sessionId"], "message": "Book MR 1362 at 8:40am",
                                           "action": {"type": "select_flight", "flightId": "mr1362-2026-12-11"}}).json()
    assert again["sessionId"] == first["sessionId"] and again["suggestions"] == []
    other = client.post("/api/chat", json={"message": "hi"}).json()
    assert other["sessionId"] != first["sessionId"]
    assert client.get("/api/health").json() == {"status": "ok"}
