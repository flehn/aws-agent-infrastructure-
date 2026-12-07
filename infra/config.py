from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from constructs import Construct


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class PlatformConfig:
    """Centralized, toggleable configuration for all stacks in the template."""

    project_name: str = "agentcore-app"
    environment: str = "dev"

    # Optional architecture modules
    enable_frontend: bool = True
    enable_alb: bool = True
    enable_waf: bool = True
    enable_agentcore_memory: bool = True
    enable_agentcore_gateway: bool = False
    enable_vpc_endpoints: bool = False

    # Networking & Runtime
    max_azs: int = 2
    nat_gateways: int = 1
    agentcore_network_mode: str = "VPC"  # "VPC" or "PUBLIC"
    bedrock_model_id: str = "us.anthropic.claude-sonnet-4-20250514-v1:0"

    # Container build override (useful in CI or pre-built ECR pipelines)
    skip_docker_build: bool = False
    agent_image_uri: str = ""

    @property
    def is_prod(self) -> bool:
        return self.environment.lower() == "prod"

    @property
    def prefix(self) -> str:
        return f"{self.project_name}-{self.environment}"

    @property
    def safe_underscore_prefix(self) -> str:
        """Bedrock AgentCore Runtime/Memory names allow [a-zA-Z][a-zA-Z0-9_]{0,47}."""
        sanitized = "".join(ch if ch.isalnum() else "_" for ch in self.prefix)
        if not sanitized or not sanitized[0].isalpha():
            sanitized = f"ac_{sanitized}"
        return sanitized[:40]

    @classmethod
    def from_context(cls, scope: Construct) -> PlatformConfig:
        env_name = str(scope.node.try_get_context("environment") or "dev")
        is_prod = env_name.lower() == "prod"

        return cls(
            project_name=str(scope.node.try_get_context("project_name") or "agentcore-app"),
            environment=env_name,
            enable_frontend=_as_bool(scope.node.try_get_context("enable_frontend"), True),
            enable_alb=_as_bool(scope.node.try_get_context("enable_alb"), True),
            enable_waf=_as_bool(scope.node.try_get_context("enable_waf"), True),
            enable_agentcore_memory=_as_bool(
                scope.node.try_get_context("enable_agentcore_memory"), True
            ),
            enable_agentcore_gateway=_as_bool(
                scope.node.try_get_context("enable_agentcore_gateway"), False
            ),
            enable_vpc_endpoints=_as_bool(
                scope.node.try_get_context("enable_vpc_endpoints"), is_prod
            ),
            max_azs=int(scope.node.try_get_context("max_azs") or (3 if is_prod else 2)),
            nat_gateways=int(scope.node.try_get_context("nat_gateways") or (2 if is_prod else 1)),
            agentcore_network_mode=str(
                scope.node.try_get_context("agentcore_network_mode") or "VPC"
            ).upper(),
            bedrock_model_id=str(
                scope.node.try_get_context("bedrock_model_id")
                or "us.anthropic.claude-sonnet-4-20250514-v1:0"
            ),
            skip_docker_build=_as_bool(scope.node.try_get_context("skip_docker_build"), False),
            agent_image_uri=str(scope.node.try_get_context("agent_image_uri") or ""),
        )
