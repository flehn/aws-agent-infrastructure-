from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

AGENT_DIR = Path(__file__).resolve().parents[1] / "agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from app.agent import AgentRunner  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage import MessageRecord, SessionStore  # noqa: E402


class _FakeSessionStore(SessionStore):
    def __init__(self) -> None:
        self._sessions: dict[str, list[MessageRecord]] = {}

    def append_message(
        self, session_id: str, user_id: str, role: str, content: str
    ) -> MessageRecord:
        record = MessageRecord(
            session_id=session_id,
            user_id=user_id,
            role=role,
            content=content,
            timestamp_ms=int(time.time() * 1000),
        )
        self._sessions.setdefault(session_id, []).append(record)
        return record

    def list_messages(self, session_id: str, limit: int = 20) -> list[MessageRecord]:
        return self._sessions.get(session_id, [])[-limit:]


class _FakeAgentRunner(AgentRunner):
    def run(self, prompt: str, history: list[MessageRecord]) -> str:
        return f"Reply ({len(history)} prior): {prompt}"


def _build_client() -> TestClient:
    settings = Settings(
        aws_region="us-east-1",
        bedrock_model_id="test-model",
        dynamodb_table_name="test-table",
        session_ttl_days=30,
        system_prompt="Test prompt",
        max_history_messages=20,
        cors_allow_origins=(),
    )
    app = create_app(
        settings=settings,
        store=_FakeSessionStore(),
        runner=_FakeAgentRunner(),
    )
    return TestClient(app)


def test_ping_contract() -> None:
    client = _build_client()
    response = client.get("/ping")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "Healthy"
    assert isinstance(body["time_of_last_update"], int)


def test_invocations_and_session_persistence() -> None:
    client = _build_client()

    first = client.post(
        "/invocations",
        json={"prompt": "Hello AgentCore", "session_id": "sess-1", "user_id": "user-1"},
    )
    assert first.status_code == 200
    body = first.json()
    assert body["session_id"] == "sess-1"
    assert body["model_id"] == "test-model"
    assert body["response"] == "Reply (0 prior): Hello AgentCore"

    second = client.post(
        "/invocations",
        json={"prompt": "Follow up", "session_id": "sess-1", "user_id": "user-1"},
    )
    assert second.status_code == 200
    assert second.json()["response"] == "Reply (2 prior): Follow up"

    history = client.get("/sessions/sess-1")
    assert history.status_code == 200
    messages = history.json()["messages"]
    assert len(messages) == 4
    assert [m["role"] for m in messages] == ["user", "assistant", "user", "assistant"]


def test_invocations_respects_agentcore_session_header() -> None:
    client = _build_client()
    response = client.post(
        "/invocations",
        headers={"X-Amzn-Bedrock-AgentCore-Runtime-Session-Id": "hdr-session-42"},
        json={"prompt": "Header test"},
    )
    assert response.status_code == 200
    assert response.json()["session_id"] == "hdr-session-42"
