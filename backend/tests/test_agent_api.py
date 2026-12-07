from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

AGENT_DIR = Path(__file__).resolve().parents[1] / "agent"
if str(AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(AGENT_DIR))

from app.agent import MockAgentRunner  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.storage import InMemorySessionStore  # noqa: E402


def _build_client() -> TestClient:
    app = create_app(
        settings=Settings(local_mock_mode=True, bedrock_model_id="test-model"),
        store=InMemorySessionStore(),
        runner=MockAgentRunner(),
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
    assert "Hello AgentCore" in body["response"]

    second = client.post(
        "/invocations",
        json={"prompt": "Follow up", "session_id": "sess-1", "user_id": "user-1"},
    )
    assert second.status_code == 200
    assert "2 prior messages" in second.json()["response"]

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
