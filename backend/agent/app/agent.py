from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import boto3

from app.config import Settings
from app.storage import MessageRecord


class AgentRunner(ABC):
    """Framework-agnostic agent interface.

    Swap this implementation with Strands Agents, LangGraph, CrewAI, LlamaIndex,
    or any custom orchestration loop while keeping the AgentCore HTTP contract intact.
    """

    @abstractmethod
    def run(self, prompt: str, history: list[MessageRecord]) -> str:
        raise NotImplementedError


class MockAgentRunner(AgentRunner):
    """Deterministic local runner for offline development and automated tests."""

    def run(self, prompt: str, history: list[MessageRecord]) -> str:
        return f"[local-mock] Echo ({len(history)} prior messages): {prompt}"


class BedrockConverseAgentRunner(AgentRunner):
    """Minimal Amazon Bedrock Converse API runner (zero extra framework dependencies)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client = boto3.client("bedrock-runtime", region_name=settings.aws_region)

    def run(self, prompt: str, history: list[MessageRecord]) -> str:
        messages: list[dict[str, Any]] = [
            {"role": item.role, "content": [{"text": item.content}]}
            for item in history
            if item.role in ("user", "assistant")
        ]
        messages.append({"role": "user", "content": [{"text": prompt}]})

        response = self._client.converse(
            modelId=self._settings.bedrock_model_id,
            system=[{"text": self._settings.system_prompt}],
            messages=messages,
        )
        blocks = response.get("output", {}).get("message", {}).get("content", [])
        text_parts = [block["text"] for block in blocks if "text" in block]
        return "\n".join(text_parts) if text_parts else ""
