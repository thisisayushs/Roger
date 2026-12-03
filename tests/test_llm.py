import pytest

from core.llm import build_chat, extract_json


def history(n):
    h = []
    for i in range(n):
        h += [{"role": "user", "content": f"u{i}"}, {"role": "assistant", "content": f"a{i}"}]
    return h


def test_system_prompt_survives_a_long_conversation():
    # The course's prepare_text keeps messages[-4:], which drops the system prompt after 2 exchanges.
    msgs = build_chat("You are Roger.", history(5), "u5", n_exchanges=2)
    assert msgs[0] == {"role": "system", "content": "You are Roger."}
    assert [m["content"] for m in msgs[1:]] == ["u3", "a3", "u4", "a4", "u5"]


def test_replies_keep_the_assistant_role():
    msgs = build_chat("sys", history(2), "next")
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user", "assistant", "user"]
    with pytest.raises(ValueError):
        build_chat("sys", [{"role": "system", "content": "a reply stored the main.py way"}], "next")


def test_window_never_starts_with_an_assistant_turn():
    h = [{"role": "assistant", "content": "greeting"}] + history(2)
    msgs = build_chat("sys", h, "next", n_exchanges=0)
    assert [m["role"] for m in msgs] == ["system", "user"]
    msgs = build_chat("sys", h[:3], "next", n_exchanges=1)
    assert msgs[1]["role"] == "user"


def test_extract_json_tolerates_fences_and_chatter():
    assert extract_json('Sure!\n```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('["x", "y"] and some trailing text') == ["x", "y"]
    with pytest.raises(ValueError):
        extract_json("no json here")
