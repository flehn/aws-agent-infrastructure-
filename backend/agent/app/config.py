from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    aws_region: str = os.getenv("AWS_REGION", "us-east-1")
    bedrock_model_id: str = os.getenv(
        "BEDROCK_MODEL_ID",
        "us.anthropic.claude-sonnet-4-20250514-v1:0",
    )
    dynamodb_table_name: str = os.getenv("DYNAMODB_TABLE_NAME", "")
    session_ttl_days: int = int(os.getenv("SESSION_TTL_DAYS", "30"))
    local_mock_mode: bool = os.getenv("LOCAL_MOCK_MODE", "false").lower() == "true"
    system_prompt: str = os.getenv(
        "AGENT_SYSTEM_PROMPT",
        "You are a helpful, concise enterprise AI assistant running on Amazon Bedrock AgentCore.",
    )
    max_history_messages: int = int(os.getenv("MAX_HISTORY_MESSAGES", "20"))


def get_settings() -> Settings:
    return Settings(
        aws_region=os.getenv("AWS_REGION", "us-east-1"),
        bedrock_model_id=os.getenv(
            "BEDROCK_MODEL_ID",
            "us.anthropic.claude-sonnet-4-20250514-v1:0",
        ),
        dynamodb_table_name=os.getenv("DYNAMODB_TABLE_NAME", ""),
        session_ttl_days=int(os.getenv("SESSION_TTL_DAYS", "30")),
        local_mock_mode=os.getenv("LOCAL_MOCK_MODE", "false").lower() == "true",
        system_prompt=os.getenv(
            "AGENT_SYSTEM_PROMPT",
            "You are a helpful, concise enterprise AI assistant running on "
            "Amazon Bedrock AgentCore.",
        ),
        max_history_messages=int(os.getenv("MAX_HISTORY_MESSAGES", "20")),
    )
