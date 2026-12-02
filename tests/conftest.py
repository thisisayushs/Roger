import json
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.tools.mockdata import build_database  # noqa: E402

TODAY = date(2026, 12, 2)  # a Wednesday


class ScriptedLLM:
    """Stands in for Qwen: returns a scripted NLU result for each user utterance.

    For NLG rewording calls it echoes the template reply, so the fact check passes.
    """

    def __init__(self, script: dict[str, dict]):
        self.script = script
        self.calls: list[list[dict]] = []

    def _utterance(self, messages):
        return messages[-1]["content"].rsplit("User: ", 1)[-1].strip()

    def chat(self, messages, config=None):
        self.calls.append(messages)
        content = messages[-1]["content"]
        if "Assistant reply: " in content:
            return content.split("Assistant reply: ", 1)[1]
        return json.dumps(self.script[self._utterance(messages)])

    def chat_json(self, messages, config=None, retries=2):
        return json.loads(self.chat(messages, config))


@pytest.fixture(scope="session")
def db_path(tmp_path_factory):
    return build_database(tmp_path_factory.mktemp("db") / "roger.sqlite")


@pytest.fixture
def fresh_db(tmp_path):
    return build_database(tmp_path / "roger.sqlite")
