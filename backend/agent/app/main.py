from __future__ import annotations

import time
import uuid
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.agent import AgentRunner, BedrockConverseAgentRunner, MockAgentRunner
from app.config import Settings, get_settings
from app.storage import DynamoDBSessionStore, InMemorySessionStore, SessionStore


class InvocationRequest(BaseModel):
    prompt: str = Field(
        ..., min_length=1, max_length=32000, description="User prompt for the agent"
    )
    session_id: str | None = Field(default=None, description="Conversation session identifier")
    user_id: str | None = Field(default=None, description="Authenticated user identifier")
    metadata: dict[str, Any] = Field(default_factory=dict)


class InvocationResponse(BaseModel):
    response: str
    session_id: str
    model_id: str
    timestamp_ms: int


class PingResponse(BaseModel):
    status: str
    time_of_last_update: int


def create_app(
    settings: Settings | None = None,
    store: SessionStore | None = None,
    runner: AgentRunner | None = None,
) -> FastAPI:
    cfg = settings or get_settings()

    if store is None:
        if cfg.dynamodb_table_name and not cfg.local_mock_mode:
            store = DynamoDBSessionStore(
                table_name=cfg.dynamodb_table_name,
                region_name=cfg.aws_region,
                ttl_days=cfg.session_ttl_days,
            )
        else:
            store = InMemorySessionStore()

    if runner is None:
        runner = MockAgentRunner() if cfg.local_mock_mode else BedrockConverseAgentRunner(cfg)

    app = FastAPI(
        title="AWS Bedrock AgentCore Starter",
        version="0.1.0",
        description=(
            "Framework-agnostic FastAPI runtime implementing the "
            "Bedrock AgentCore HTTP contract."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.get("/ping", response_model=PingResponse)
    def ping() -> PingResponse:
        """Required Bedrock AgentCore Runtime health check endpoint."""
        return PingResponse(status="Healthy", time_of_last_update=int(time.time()))

    @app.post("/invocations", response_model=InvocationResponse)
    def invocations(
        payload: InvocationRequest,
        x_amzn_bedrock_agentcore_runtime_session_id: str | None = Header(default=None),
    ) -> InvocationResponse:
        """Required Bedrock AgentCore Runtime invocation endpoint."""
        session_id = (
            payload.session_id or x_amzn_bedrock_agentcore_runtime_session_id or str(uuid.uuid4())
        )
        user_id = payload.user_id or "anonymous"

        history = store.list_messages(session_id=session_id, limit=cfg.max_history_messages)
        try:
            answer = runner.run(prompt=payload.prompt, history=history)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Agent invocation failed: {exc}") from exc

        store.append_message(
            session_id=session_id, user_id=user_id, role="user", content=payload.prompt
        )
        store.append_message(
            session_id=session_id, user_id=user_id, role="assistant", content=answer
        )

        return InvocationResponse(
            response=answer,
            session_id=session_id,
            model_id=cfg.bedrock_model_id,
            timestamp_ms=int(time.time() * 1000),
        )

    @app.get("/sessions/{session_id}")
    def get_session_messages(session_id: str) -> dict[str, Any]:
        """Returns persisted conversation history for a session."""
        records = store.list_messages(session_id=session_id, limit=cfg.max_history_messages)
        return {
            "session_id": session_id,
            "messages": [
                {
                    "role": r.role,
                    "content": r.content,
                    "timestamp_ms": r.timestamp_ms,
                }
                for r in records
            ],
        }

    return app


app = create_app()
