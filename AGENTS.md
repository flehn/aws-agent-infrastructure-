# Agent Instructions

This repository is a scalable AWS system design template centered on **Amazon Bedrock AgentCore**, **AWS CDK (Python)**, **Amazon Cognito**, **Amazon DynamoDB**, an optional **ALB + WAF** edge layer, and an optional **React (Vite) + CloudFront/S3** frontend.

## Project Conventions

- **Infrastructure as Code**: All AWS resources live in `infra/` using AWS CDK v2 (Python). Never provision production resources manually via ad-hoc CLI commands.
- **Feature Toggles**: Environment and feature flags (`enable_frontend`, `enable_alb`, `enable_waf`, `enable_agentcore_memory`, `enable_agentcore_gateway`, `enable_vpc_endpoints`) are centralized in `infra/config.py` and overridable via `infra/cdk.json` or `cdk -c key=value`.
- **Backend Agent Contract**: `backend/agent/` is a framework-agnostic FastAPI container implementing the Amazon Bedrock AgentCore Runtime HTTP protocol contract (`GET /ping`, `POST /invocations`, port `8080`, `linux/arm64`). Keep agent orchestration decoupled from the HTTP transport so frameworks (Strands Agents, LangGraph, CrewAI, etc.) can be swapped cleanly.
- **Verification**: Always run `pytest` (both `backend/tests` and `infra/tests`) and `ruff check` after modifying Python code, and `npm run build` inside `frontend/` after modifying frontend code.

## AWS Agent Toolkit Rules

Based on the official [Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws) rules (`rules/aws-agent-rules.md`):

- Where these AWS rules conflict with project-specific instructions above, the project's instructions take precedence.
- **Prefer the AWS MCP Server** for AWS interactions (configured in `.mcp.json`, `.vscode/mcp.json`, and `.kiro/settings/mcp.json`) — it provides sandboxed execution, observability, and audit logging. If unavailable, fall back to the AWS CLI.
- **Discover and load AWS Skills first**: For any AWS task or question — building, configuring, migrating, debugging, writing SDK code, or authoring CDK stacks — first call `aws___search_documentation` with topic `agent_skills` and load the matching skill with `aws___retrieve_skill` (or use locally installed skills from `scripts/setup-aws-toolkit.sh`). Do this even when you think you know the answer, because skills carry current service behavior.
- **Verify against documentation**: When uncertain about specific AWS details (API parameters, permissions, limits, CloudFormation properties), verify via AWS MCP Server documentation search rather than guessing.
- **Infrastructure as Code & Well-Architected**: Prefer AWS CDK over direct CLI mutations and follow AWS Well-Architected Framework pillars (Operational Excellence, Security, Reliability, Performance Efficiency, Cost Optimization, Sustainability).
- **Naming**: Do not use em dashes in AWS resource names or descriptions. Use hyphens (`-`) or underscores (`_`) as required by each AWS service.
- **Evidence-based debugging**: When diagnosing deployments or runtime failures, inspect the live deployed stack/version/logs completely before drawing conclusions. Label unverified hypotheses explicitly.

## Secret Safety

- Never hardcode AWS credentials, API keys, JWT secrets, or `.env` values in code or commit them to git.
- MUST load the `aws-secrets-manager` skill first for any secret, credential, API key, token, or password task.
- MUST NOT call `secretsmanager get-secret-value` or `batch-get-secret-value` directly into agent context. Use dynamic references (`{{resolve:secretsmanager:secret-id:SecretString:json-key}}`) or `asm-exec` so secrets resolve at runtime without entering context.
