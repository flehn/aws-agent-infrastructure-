from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

BFF_MAIN_PATH = Path(__file__).resolve().parents[1] / "bff" / "app" / "main.py"
_SPEC = importlib.util.spec_from_file_location("bff_main", BFF_MAIN_PATH)
assert _SPEC and _SPEC.loader
_BFF_MOD = importlib.util.module_from_spec(_SPEC)
sys.modules["bff_main"] = _BFF_MOD
_SPEC.loader.exec_module(_BFF_MOD)


class _StubAgentCoreClient:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def invoke_agent_runtime(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        payload = json.loads(kwargs["payload"].decode("utf-8"))
        body = json.dumps(
            {
                "response": f"AgentCore handled: {payload['prompt']}",
                "session_id": kwargs["runtimeSessionId"],
            }
        ).encode("utf-8")
        return {"response": io.BytesIO(body)}


def test_bff_ping_and_auth_enforcement() -> None:
    stub = _StubAgentCoreClient()
    app = _BFF_MOD.create_app(
        aws_region="us-east-1",
        agent_runtime_arn="arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/test",
        require_auth=True,
        agentcore_client=stub,
    )
    client = TestClient(app)

    assert client.get("/ping").status_code == 200

    unauth = client.post("/api/invocations", json={"prompt": "hi"})
    assert unauth.status_code == 401

    authed = client.post(
        "/api/invocations",
        headers={"Authorization": "Bearer test-jwt-token"},
        json={"prompt": "Deploy check", "session_id": "sess-99"},
    )
    assert authed.status_code == 200
    assert authed.json()["response"] == "AgentCore handled: Deploy check"
    assert len(stub.calls) == 1
    assert stub.calls[0]["runtimeSessionId"] == "sess-99"


def test_bff_cognito_rs256_jwt_verification_and_expiration() -> None:
    import time
    from types import SimpleNamespace

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()

    class _StubJwkClient:
        def get_signing_key_from_jwt(self, _token: str) -> Any:
            return SimpleNamespace(key=public_key)

    user_pool_id = "us-east-1_TestPool123"
    client_id = "test-web-client-id"
    issuer = f"https://cognito-idp.us-east-1.amazonaws.com/{user_pool_id}"

    auth_mod_path = Path(__file__).resolve().parents[1] / "bff" / "app" / "auth.py"
    spec = importlib.util.spec_from_file_location("bff_auth_test", auth_mod_path)
    assert spec and spec.loader
    auth_mod = importlib.util.module_from_spec(spec)
    sys.modules["bff_auth_test"] = auth_mod
    spec.loader.exec_module(auth_mod)

    verifier = auth_mod.CognitoJwtVerifier(
        region="us-east-1",
        user_pool_id=user_pool_id,
        client_id=client_id,
        enforce_auth=True,
        jwk_client=_StubJwkClient(),
    )

    stub = _StubAgentCoreClient()
    app = _BFF_MOD.create_app(
        aws_region="us-east-1",
        agent_runtime_arn="arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/test",
        require_auth=True,
        jwt_verifier=verifier,
        agentcore_client=stub,
    )
    client = TestClient(app)

    now = int(time.time())
    valid_token = jwt.encode(
        {
            "sub": "user-123",
            "email": "user@example.com",
            "token_use": "access",
            "client_id": client_id,
            "iss": issuer,
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
    )
    ok_res = client.post(
        "/api/invocations",
        headers={"Authorization": f"Bearer {valid_token}"},
        json={"prompt": "Hello", "session_id": "sess-1"},
    )
    assert ok_res.status_code == 200
    sent_payload = json.loads(stub.calls[-1]["payload"].decode("utf-8"))
    assert sent_payload["metadata"]["user_id"] == "user-123"

    expired_token = jwt.encode(
        {
            "sub": "user-123",
            "token_use": "access",
            "client_id": client_id,
            "iss": issuer,
            "exp": now - 60,
        },
        private_key,
        algorithm="RS256",
    )
    expired_res = client.post(
        "/api/invocations",
        headers={"Authorization": f"Bearer {expired_token}"},
        json={"prompt": "Hello", "session_id": "sess-2"},
    )
    assert expired_res.status_code == 401
    assert expired_res.json()["detail"] == "Invalid or expired Cognito access token."

    wrong_client_token = jwt.encode(
        {
            "sub": "user-123",
            "token_use": "access",
            "client_id": "other-client",
            "iss": issuer,
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
    )
    wrong_res = client.post(
        "/api/invocations",
        headers={"Authorization": f"Bearer {wrong_client_token}"},
        json={"prompt": "Hello", "session_id": "sess-3"},
    )
    assert wrong_res.status_code == 401

