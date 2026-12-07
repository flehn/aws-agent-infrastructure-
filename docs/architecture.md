# System Design & Architecture

This template implements a **modular, production-ready AWS architecture** centered on **Amazon Bedrock AgentCore**, designed to scale cleanly from rapid prototype (`dev`) to multi-AZ production (`prod`).

## Architecture Overview

```mermaid
flowchart LR
    User["User / Client"] --> CF["CloudFront + S3 (OAC)\nOptional Frontend"]
    CF -->|"/api/*"| WAF["AWS WAFv2\nManaged Rules + Rate Limit"]
    WAF --> ALB["Application Load Balancer\nOptional Edge"]
    ALB --> BFF["ECS Fargate BFF / Proxy\nARM64 Autoscaling"]
    User -->|"Cognito OIDC Login"| Cognito["Amazon Cognito\nUser Pool + PKCE"]
    BFF -->|"InvokeAgentRuntime / Converse"| AgentCore["Amazon Bedrock AgentCore\nRuntime (ARM64 FastAPI)"]
    User -.->|"Direct JWT Invoke\n(when ALB disabled)" .-> AgentCore
    AgentCore --> Bedrock["Amazon Bedrock\nFoundation Models"]
    AgentCore --> Memory["AgentCore Memory\n(Optional)"]
    AgentCore --> Gateway["AgentCore Gateway\nMCP Tools (Optional)"]
    AgentCore --> DDB["Amazon DynamoDB\nSessions + GSI1 + TTL"]
    BFF --> DDB
    AgentCore --> Obs["CloudWatch Logs & X-Ray"]
```

## Stack Breakdown

| Stack | Key Resources | Scaling & Security Highlights |
| --- | --- | --- |
| `NetworkStack` | Multi-AZ VPC (Public / Private Egress / Isolated), Gateway Endpoints (DynamoDB, S3), optional Interface Endpoints | Keeps DynamoDB & S3 traffic off the public internet at zero data-transfer cost. Prod enables Bedrock/ECR/Logs Interface Endpoints. |
| `AuthStack` | Cognito User Pool, PKCE OAuth 2.0 Web Client, Hosted UI Domain, OIDC Discovery URL | Enforces strong passwords, optional/required OTP MFA, and exports the OIDC discovery URL wired directly into AgentCore JWT authorization. |
| `DataStack` | DynamoDB Single-Table (`PK`, `SK`, `GSI1`), DynamoDB Streams, TTL (`expires_at`) | `PAY_PER_REQUEST` on-demand scaling, AWS-managed encryption, Point-in-Time Recovery + deletion protection in `prod`. |
| `AgentCoreStack` | `CfnRuntime` (ARM64 HTTP container), Least-Privilege IAM Role, optional `CfnMemory` & `CfnGateway`, CloudWatch Log Group | Confused-deputy `aws:SourceAccount` trust condition, inbound Cognito JWT authorizer, VPC or PUBLIC network mode. |
| `EdgeStack` *(toggleable)* | ALB + ECS Fargate BFF (ARM64), AWS WAFv2 Regional WebACL, Private S3 + CloudFront (OAC) | S3 blocks all public access; CloudFront enforces HTTPS + Security Headers and proxies `/api/*` to the ALB to eliminate CORS issues. |

## DynamoDB Single-Table Access Patterns

| Entity | `PK` | `SK` | `GSI1PK` | `GSI1SK` |
| --- | --- | --- | --- | --- |
| Session Message | `SESSION#<session_id>` | `MSG#<epoch_ms>#<role>` | `USER#<user_id>` | `SESSION#<session_id>#<epoch_ms>` |

- **Load recent messages for a session**: `Query` on `PK = SESSION#<session_id>`, `SK begins_with MSG#`, `ScanIndexForward = false`, `Limit = 20`.
- **List sessions for a user**: `Query` on `GSI1` where `GSI1PK = USER#<user_id>`.
- **Automatic retention**: Items include `expires_at` (Unix epoch seconds) managed by DynamoDB TTL.

## Swapping the Agent Framework

`backend/agent/app/agent.py` defines a tiny `AgentRunner` interface. The HTTP server (`GET /ping`, `POST /invocations` on port `8080`) adheres to the [Amazon Bedrock AgentCore Runtime HTTP protocol contract](https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/runtime-http-protocol-contract.html). To adopt **Strands Agents**, **LangGraph**, **CrewAI**, or **LlamaIndex**, replace `BedrockConverseAgentRunner` without touching the Dockerfile, CDK stacks, or auth layer.
