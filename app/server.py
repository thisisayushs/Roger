"""HTTP backend for the web UI: `POST /api/chat`, as documented in web/README.md.

Run on the VM:   python -m app.server            (http://localhost:8000/api)
Then in web/.env.local:   VITE_API_BASE_URL=http://localhost:8000/api

Which dialogue system answers is chosen with --system. For now there is only the
one-prompt baseline (notebook 1); the modular pipeline is added as we go.
"""

from __future__ import annotations

import argparse
import threading
import time
import uuid
from collections.abc import Callable
from datetime import date
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from baselines.one_prompt import SUGGESTIONS, OnePromptRoger, load_catalog

SESSION_TTL_S = 2 * 60 * 60


class UserAction(BaseModel):
    type: Literal["select_flight"]
    flightId: str


class ChatRequest(BaseModel):
    sessionId: str | None = None
    message: str
    action: UserAction | None = None


class ChatResponse(BaseModel):
    sessionId: str
    reply: str
    flights: list[dict[str, Any]] = []
    suggestions: list[str] = []


class SessionStore:
    """In-memory conversations, dropped after two idle hours."""

    def __init__(self, factory: Callable[[], Any], ttl_s: float = SESSION_TTL_S):
        self.factory = factory
        self.ttl_s = ttl_s
        self._sessions: dict[str, tuple[Any, float]] = {}
        self._lock = threading.Lock()

    def get(self, session_id: str | None) -> tuple[str, Any]:
        now = time.monotonic()
        with self._lock:
            for sid in [s for s, (_, seen) in self._sessions.items() if now - seen > self.ttl_s]:
                del self._sessions[sid]
            if session_id and session_id in self._sessions:
                convo = self._sessions[session_id][0]
            else:
                session_id, convo = uuid.uuid4().hex, self.factory()
            self._sessions[session_id] = (convo, now)
        return session_id, convo


def create_app(factory: Callable[[], Any], allowed_origins: list[str] | None = None) -> FastAPI:
    app = FastAPI(title="Roger")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins or ["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["POST", "GET"],
        allow_headers=["Content-Type"],
    )
    sessions = SessionStore(factory)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        # Plain `def`: FastAPI runs it in a worker thread, so a slow model call doesn't block the server.
        is_new = req.sessionId is None
        session_id, convo = sessions.get(req.sessionId)
        out = convo.respond(req.message)
        return ChatResponse(
            sessionId=session_id,
            reply=out["reply"],
            flights=out.get("flights", []),
            suggestions=SUGGESTIONS if is_new else [],
        )

    return app


def one_prompt_factory(llm: Any, today: date | None = None) -> Callable[[], OnePromptRoger]:
    catalog = load_catalog()
    return lambda: OnePromptRoger(llm=llm, catalog=catalog, today=today or date.today())


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Roger's backend for the web UI.")
    parser.add_argument("--system", choices=["one_prompt"], default="one_prompt")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    import uvicorn

    from core.llm import LLM

    llm = LLM()  # loads Qwen on first use, shared by all conversations
    app = create_app(one_prompt_factory(llm))
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
