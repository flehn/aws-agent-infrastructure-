from __future__ import annotations

import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Protocol

import boto3
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

_APP_DIR = str(Path(__file__).resolve().parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from auth import CognitoJwtVerifier  # noqa: E402


class AgentCoreClient(Protocol):
    def invoke_agent_runtime(self, **kwargs: Any) -> dict[str, Any]: ...


class BffInvocationRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=32000)
    session_id: str | None = Field(default=None)
    metadata: dict[str, Any] = Field(default_factory=dict)


def _decode_runtime_response(raw_response: Any) -> dict[str, Any]:
    if hasattr(raw_response, "read"):
        raw_bytes = raw_response.read()
        text = raw_bytes.decode("utf-8") if isinstance(raw_bytes, bytes) else str(raw_bytes)
        return json.loads(text)
    if isinstance(raw_response, (bytes, bytearray)):
        return json.loads(raw_response.decode("utf-8"))
    if isinstance(raw_response, str):
        return json.loads(raw_response)
    if isinstance(raw_response, dict):
        return raw_response
    return {"response": str(raw_response)}


def create_app(
    *,
    aws_region: str | None = None,
    agent_runtime_arn: str | None = None,
    require_auth: bool | None = None,
    cognito_user_pool_id: str | None = None,
    cognito_client_id: str | None = None,
    jwt_verifier: CognitoJwtVerifier | None = None,
    agentcore_client: AgentCoreClient | None = None,
) -> FastAPI:
    region = aws_region or os.getenv("AWS_REGION", "us-east-1")
    runtime_arn = (
        agent_runtime_arn
        if agent_runtime_arn is not None
        else os.getenv("AGENT_RUNTIME_ARN", "")
    )
    enforce_auth = (
        require_auth
        if require_auth is not None
        else os.getenv("REQUIRE_AUTH_HEADER", "true").lower() == "true"
    )
    user_pool_id = (
        cognito_user_pool_id
        if cognito_user_pool_id is not None
        else os.getenv("COGNITO_USER_POOL_ID", "")
    )
    client_id = (
        cognito_client_id
        if cognito_client_id is not None
        else os.getenv("COGNITO_CLIENT_ID", "")
    )

    if not runtime_arn:
        raise ValueError("AGENT_RUNTIME_ARN must be configured for the Edge BFF service.")

    verifier = jwt_verifier or CognitoJwtVerifier(
        region=region,
        user_pool_id=user_pool_id,
        client_id=client_id,
        enforce_auth=enforce_auth,
    )

    client: AgentCoreClient = agentcore_client or boto3.client(
        "bedrock-agentcore", region_name=region
    )

    app = FastAPI(
        title="AWS Bedrock AgentCore Edge BFF",
        version="1.0.0",
        description=(
            "Load-balanced API edge forwarding authenticated requests to "
            "Amazon Bedrock AgentCore Runtime."
        ),
    )

    @app.get("/ping")
    def ping() -> dict[str, Any]:
        return {"status": "Healthy", "time_of_last_update": int(time.time())}

    @app.post("/api/invocations")
    @app.post("/invocations")
    def invoke_agent(
        payload: BffInvocationRequest,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = verifier.authenticate(authorization)

        session_id = payload.session_id or str(uuid.uuid4())
        metadata = {**payload.metadata, "user_id": user.user_id}
        body = json.dumps(
            {
                "prompt": payload.prompt,
                "session_id": session_id,
                "metadata": metadata,
            }
        ).encode("utf-8")

        try:
            result = client.invoke_agent_runtime(
                agentRuntimeArn=runtime_arn,
                runtimeSessionId=session_id,
                payload=body,
            )
        except Exception as exc:
            raise HTTPException(
                status_code=502, detail=f"AgentCore Runtime invocation failed: {exc}"
            ) from exc

        return _decode_runtime_response(result.get("response", result))

    return app
