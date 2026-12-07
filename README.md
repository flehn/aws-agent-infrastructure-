# AWS Bedrock AgentCore Infrastructure Template

[![CI](https://github.com/flehn/aws-agent-infrastructure-/actions/workflows/ci.yml/badge.svg)](https://github.com/flehn/aws-agent-infrastructure-/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![AWS CDK](https://img.shields.io/badge/AWS%20CDK-v2%20Python-orange.svg)](https://docs.aws.amazon.com/cdk/v2/guide/home.html)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB.svg)](https://www.python.org/)

A production-ready **GitHub template repository** for building scalable AI agent systems on AWS — powered by **Amazon Bedrock AgentCore**, **AWS CDK v2 (Python)**, **Amazon Cognito**, **Amazon DynamoDB**, an optional **CloudFront + WAFv2 + ALB + ECS Fargate BFF** edge layer, and an optional **React (Vite)** frontend.

Pre-configured with the official **[Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws)** (AWS MCP Server, Agent Skills installer, and `AGENTS.md` / `CLAUDE.md` rules) so AI coding assistants work with current AWS APIs and Well-Architected best practices out of the box.

---

## Architecture & Request Flow

```mermaid
flowchart LR
    Client["Browser / Client"] -->|"HTTPS"| CF["Amazon CloudFront\n+ Private S3 (OAC)"]
    CF -->|"/api/*"| WAF["AWS WAFv2\nRegional WebACL"]
    WAF --> ALB["Application Load Balancer"]
    ALB --> BFF["ECS Fargate BFF\nARM64 Autoscaling"]
    Client -->|"OAuth 2.0 + PKCE"| Cognito["Amazon Cognito\nUser Pool"]
    BFF -->|"InvokeAgentRuntime"| AgentCore["Amazon Bedrock AgentCore\nRuntime (ARM64 FastAPI)"]
    Client -.->|"Direct Cognito JWT\n(when ALB disabled)" .-> AgentCore
    AgentCore --> Bedrock["Amazon Bedrock\nFoundation Models"]
    AgentCore --> Memory["AgentCore Memory\n(Optional)"]
    AgentCore --> Gateway["AgentCore Gateway\nMCP (Optional)"]
    AgentCore --> DDB["Amazon DynamoDB\nSessions + GSI1 + TTL"]
    BFF -->|"Read Sessions"| DDB
```

### How Each Layer Works

1. **Identity (`AuthStack` — Amazon Cognito):** Users sign in via OAuth 2.0 Authorization Code + PKCE and receive a JWT access token. Cognito's OIDC discovery URL is wired directly into AgentCore's inbound `CustomJWTAuthorizer`.
2. **Global Delivery (`EdgeStack` — Amazon CloudFront + Private S3):** Serves the React SPA from a private S3 bucket using Origin Access Control (OAC) with security headers (HSTS, CSP, X-Frame-Options) and routes `/api/*` to the ALB on the same domain (no browser CORS preflights).
3. **Firewall (`EdgeStack` — AWS WAFv2 Regional WebACL):** Inspects Layer-7 HTTP/HTTPS traffic before it reaches your backend and blocks OWASP exploits (`AWSManagedRulesCommonRuleSet`), known bad inputs (`AWSManagedRulesKnownBadInputsRuleSet`), and floods (> 2,000 req / 5 min per IP).
4. **Load Balancing & Edge API (`EdgeStack` — ALB + ECS Fargate BFF):** An Application Load Balancer distributes clean traffic across autoscaling ARM64 Fargate containers (`backend/bff/`) running in private subnets. The BFF validates the Bearer token and invokes `bedrock-agentcore:InvokeAgentRuntime` with a least-privilege IAM role scoped strictly to your Runtime ARN.
5. **AI Agent Runtime (`AgentCoreStack` — Amazon Bedrock AgentCore):** Serverless ARM64 container (`backend/agent/`) implementing the AgentCore HTTP contract (`GET /ping`, `POST /invocations` on port `8080`), running inside private VPC subnets with optional managed **AgentCore Memory** and **MCP Gateway**.
6. **Persistence (`DataStack` — Amazon DynamoDB):** Single-table on-demand (`PAY_PER_REQUEST`) NoSQL store (`PK=SESSION#<id>`, `SK=MSG#<ms>#<role>`, `GSI1` by user, `expires_at` TTL, DynamoDB Streams).
7. **Networking (`NetworkStack` — Multi-AZ VPC):** 3-tier subnets (public, private-egress, isolated) with zero-cost Gateway VPC Endpoints for DynamoDB & S3 and optional Interface VPC Endpoints in `prod`.

See [`docs/architecture.md`](./docs/architecture.md) for full DynamoDB access patterns and stack design details.

---

## `dev` vs `prod` Defaults

Passing `-c environment=prod` automatically hardens the infrastructure:

| Setting | `dev` (Default) | `prod` |
| --- | --- | --- |
| VPC Availability Zones / NAT | 2 AZs · 1 NAT Gateway | 3 AZs · 2 NAT Gateways |
| Interface VPC Endpoints (Bedrock, ECR, Logs) | Off (uses NAT) | On |
| Cognito Self Sign-Up / MFA / Deletion Protection | Enabled · Optional OTP · Off | Disabled · Required OTP · On |
| DynamoDB PITR & Deletion Protection | Off (`DESTROY`) | On (`RETAIN`) |
| ECS Fargate BFF Scaling | 1–4 tasks | 2–10 tasks · Enhanced Insights |
| CloudWatch Log Retention | 30 days | 90 days (`RETAIN`) |

---

## Feature Toggles

Toggle modules in [`infra/cdk.json`](./infra/cdk.json) or via CDK context flags (`-c key=value`):

| Flag | Default (`dev`) | Description |
| --- | --- | --- |
| `enable_frontend` | `true` | Private S3 bucket + CloudFront distribution (OAC + security headers) |
| `enable_alb` | `true` | Internet-facing ALB + ARM64 ECS Fargate BFF invoking AgentCore |
| `enable_waf` | `true` | AWS WAFv2 Regional WebACL attached to the ALB |
| `enable_agentcore_memory` | `true` | Managed Amazon Bedrock AgentCore Memory (30-day expiry) |
| `enable_agentcore_gateway` | `false` | Amazon Bedrock AgentCore MCP Tool Gateway with Cognito JWT auth |
| `enable_vpc_endpoints` | `false` (`true` in `prod`) | Interface VPC Endpoints for Bedrock Runtime, ECR, and CloudWatch Logs |
| `agentcore_network_mode` | `"VPC"` | `"VPC"` (private subnets) or `"PUBLIC"` |
| `auth_callback_urls` / `auth_logout_urls` | `["https://localhost:5173"]` | Allowed Cognito OAuth callback/logout URLs |
| `agent_image_uri` / `bff_image_uri` | `""` | Optional pre-built ECR URIs (otherwise CDK builds ARM64 Docker assets) |

**Headless API-only example (no frontend, no ALB/WAF — clients call AgentCore directly with Cognito JWT):**
```bash
cd infra && npx aws-cdk deploy --all \
  -c project_name=my-agent \
  -c environment=prod \
  -c enable_frontend=false \
  -c enable_alb=false
```

---

## Repository Structure

```text
.
├── infra/                        # AWS CDK v2 (Python)
│   ├── app.py                    # CDK entrypoint
│   ├── platform_app.py           # Stack wiring & resource tags
│   ├── config.py                 # Typed PlatformConfig & feature toggles
│   ├── cdk.json                  # Default CDK context
│   ├── stacks/
│   │   ├── network_stack.py      # Multi-AZ VPC, DynamoDB/S3 Gateway Endpoints, SGs
│   │   ├── auth_stack.py         # Cognito User Pool, PKCE Client, OIDC Discovery URL
│   │   ├── data_stack.py         # DynamoDB Single-Table (GSI1, TTL, Streams, PITR)
│   │   ├── agentcore_stack.py    # Bedrock AgentCore Runtime, Memory, Gateway, IAM
│   │   └── edge_stack.py         # Toggleable ALB + Fargate BFF, WAFv2, CloudFront + S3
│   └── tests/                    # CDK assertion tests (full-stack & headless)
├── backend/
│   ├── agent/                    # Framework-agnostic FastAPI AgentCore Runtime (ARM64)
│   ├── bff/                      # Optional ALB Edge BFF forwarding to InvokeAgentRuntime
│   └── tests/                    # AgentCore contract & BFF unit tests
├── frontend/                     # Optional React + TypeScript + Vite SPA (Cognito PKCE)
├── scripts/
│   └── setup-aws-toolkit.sh      # Installs recommended AWS Agent Toolkit skills
├── docs/
│   ├── architecture.md           # System design & DynamoDB schema
│   └── aws-mcp-and-skills.md     # AWS MCP Server (OAuth / SigV4) & Skills guide
├── .mcp.json                     # AWS MCP Server config (Claude Code, Copilot, Cursor, etc.)
├── .vscode/mcp.json              # AWS MCP Server config (VS Code)
├── AGENTS.md / CLAUDE.md         # Project rules + official AWS Agent Toolkit rules
└── .github/workflows/ci.yml      # Automated CI (Ruff lint, pytest, CDK synth, Vite build)
```

---

## Prerequisites

- **Python 3.12+** and **Node.js 22+**
- **Docker** with ARM64 build support (`docker buildx`) when building container assets via CDK
- **AWS CLI v2.32+** authenticated (`aws login` or AWS IAM Identity Center / SSO)
- **Amazon Bedrock** model access enabled in your target AWS Region for your chosen `bedrock_model_id`

---

## Quick Start & Deployment

### 1. Create a Repo from This Template
Click **"Use this template"** at the top of GitHub, clone your new repository, and run local checks:
```bash
cp .env.example .env
make install
make frontend-install
make check
```

### 2. Connect the Agent Toolkit for AWS (MCP Server & Skills)
Install the recommended AWS Agent Skills (`amazon-bedrock`, `aws-cdk`, `aws-auth`, `aws-database`, `aws-networking`, `aws-observability`, `aws-security`, `writing-agentcore-policy`, etc.):
```bash
make toolkit-setup
```
Your AI coding assistant automatically loads the AWS MCP Server from `.mcp.json` or `.vscode/mcp.json`. See [`docs/aws-mcp-and-skills.md`](./docs/aws-mcp-and-skills.md) for OAuth vs. SigV4 setup (including Kiro).

### 3. Deploy to AWS
Bootstrap CDK once per AWS account/region, then deploy all stacks:
```bash
cd infra
npx aws-cdk bootstrap
npx aws-cdk deploy --all \
  -c project_name=my-agent \
  -c environment=dev
```

### 4. Wire & Publish the Frontend (when `enable_frontend=true`)
1. Copy the CDK outputs from `AuthStack` and `EdgeStack` into `frontend/.env.production`:
   ```env
   VITE_API_BASE_URL=/api
   VITE_COGNITO_REGION=us-east-1
   VITE_COGNITO_USER_POOL_ID=<UserPoolId>
   VITE_COGNITO_CLIENT_ID=<WebClientId>
   VITE_COGNITO_DOMAIN=<CognitoDomainPrefix>
   ```
2. Update Cognito's allowed callback/logout URLs to your CloudFront URL:
   ```bash
   cd infra && npx aws-cdk deploy my-agent-dev-auth \
     -c project_name=my-agent \
     -c auth_callback_urls="https://<CloudFrontDomain>" \
     -c auth_logout_urls="https://<CloudFrontDomain>"
   ```
3. Build and sync static assets to the private S3 bucket:
   ```bash
   make frontend-build
   aws s3 sync frontend/dist s3://<FrontendBucketName> --delete
   ```

---

## Swapping the Agent Framework

[`backend/agent/app/agent.py`](./backend/agent/app/agent.py) defines a minimal `AgentRunner` interface decoupled from the FastAPI HTTP transport (`GET /ping`, `POST /invocations`). To adopt **Strands Agents**, **LangGraph**, **CrewAI**, or **LlamaIndex**:
1. Add your framework dependency to `backend/agent/requirements.txt`.
2. Implement `AgentRunner.run(prompt, history) -> str` in `backend/agent/app/agent.py`.
3. Keep `Dockerfile`, Cognito auth, DynamoDB, and all CDK stacks unchanged.

---

## Teardown & Cost Control

To remove all `dev` resources and stop ongoing NAT Gateway / ALB / Fargate charges:
```bash
make destroy
```
*(In `prod`, stateful resources like DynamoDB, S3, Cognito, and CloudWatch Logs use `RemovalPolicy.RETAIN` by design to prevent accidental data loss.)*

## License

MIT — see [`LICENSE`](./LICENSE).
