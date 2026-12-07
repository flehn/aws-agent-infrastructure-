# AWS Bedrock AgentCore Infrastructure Template

A public, production-ready **GitHub template repository** for scalable AI agent systems on AWS — centered on **Amazon Bedrock AgentCore**, **AWS CDK (Python)**, **Amazon Cognito**, **Amazon DynamoDB**, an optional **ALB + WAF + ECS Fargate BFF** edge layer, and an optional **React (Vite) + CloudFront/S3** frontend.

Pre-configured out of the box with the official **[Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws)** (AWS MCP Server, Skills installer, and `AGENTS.md` / `CLAUDE.md` guardrails).

---

## Architecture

```mermaid
flowchart LR
    Client["Browser / API Client"] --> CF["CloudFront + S3 (OAC)\nOptional Frontend"]
    CF -->|"/api/*"| WAF["AWS WAFv2\nManaged Rules + Rate Limit"]
    WAF --> ALB["Application Load Balancer\nOptional Edge"]
    ALB --> BFF["ECS Fargate BFF\nARM64 Autoscaling"]
    Client -->|"OAuth 2.0 + PKCE"| Cognito["Amazon Cognito\nUser Pool"]
    BFF --> AgentCore["Amazon Bedrock AgentCore\nRuntime (ARM64 FastAPI)"]
    Client -.->|"Direct Cognito JWT\n(ALB disabled)" .-> AgentCore
    AgentCore --> Bedrock["Amazon Bedrock Models"]
    AgentCore --> Memory["AgentCore Memory\n(Optional)"]
    AgentCore --> Gateway["AgentCore Gateway\nMCP (Optional)"]
    AgentCore --> DDB["Amazon DynamoDB\nSessions + GSI1 + TTL"]
    BFF --> DDB
```

See [`docs/architecture.md`](./docs/architecture.md) for the full system design, DynamoDB access patterns, and framework-swapping guide.

---

## Repository Structure

```text
.
├── infra/                        # AWS CDK v2 (Python)
│   ├── app.py                    # CDK entrypoint
│   ├── platform_app.py           # Stack wiring & tags
│   ├── config.py                 # Centralized feature toggles & env presets
│   ├── cdk.json                  # Default context values
│   ├── stacks/
│   │   ├── network_stack.py      # Multi-AZ VPC, DynamoDB/S3 Gateway Endpoints, SGs
│   │   ├── auth_stack.py         # Cognito User Pool, PKCE Client, OIDC Discovery URL
│   │   ├── data_stack.py         # DynamoDB Single-Table (GSI1, TTL, Streams, PITR)
│   │   ├── agentcore_stack.py    # Bedrock AgentCore Runtime, Memory, Gateway, IAM
│   │   └── edge_stack.py         # Toggleable ALB + Fargate BFF, WAFv2, CloudFront + S3
│   └── tests/                    # CDK assertion tests (full-stack & headless modes)
├── backend/
│   ├── agent/                    # Framework-agnostic FastAPI AgentCore container (ARM64)
│   │   ├── Dockerfile            # Port 8080, non-root user, /ping healthcheck
│   │   └── app/                  # /ping, /invocations, Bedrock Converse + DynamoDB store
│   └── tests/                    # FastAPI contract unit tests
├── frontend/                     # Optional React + TypeScript + Vite starter SPA
├── scripts/
│   └── setup-aws-toolkit.sh      # Installs recommended AWS Agent Toolkit skills
├── docs/
│   ├── architecture.md           # Deep-dive system design
│   └── aws-mcp-and-skills.md     # AWS MCP Server (OAuth / SigV4) & Skills guide
├── .mcp.json                     # AWS MCP Server config (Claude Code / Copilot / etc.)
├── .vscode/mcp.json              # AWS MCP Server config (VS Code)
├── .kiro/settings/mcp.json       # AWS MCP Server config (Kiro)
├── AGENTS.md / CLAUDE.md         # Project rules + official AWS Agent Toolkit rules
└── .github/workflows/ci.yml      # Lint, pytest, CDK synth, and frontend build CI
```

---

## Feature Toggles

Customize the deployed footprint per project or environment in [`infra/cdk.json`](./infra/cdk.json) or via `-c key=value`:

| Flag | Default (`dev`) | Description |
| --- | --- | --- |
| `enable_frontend` | `true` | Provision private S3 bucket + CloudFront distribution with OAC & security headers |
| `enable_alb` | `true` | Provision internet-facing ALB + ARM64 ECS Fargate BFF/proxy service |
| `enable_waf` | `true` | Attach AWS WAFv2 Regional WebACL (Common + KnownBadInputs + IP rate limit) to ALB |
| `enable_agentcore_memory` | `true` | Provision managed Amazon Bedrock AgentCore Memory |
| `enable_agentcore_gateway` | `false` | Provision Amazon Bedrock AgentCore MCP Gateway with Cognito JWT auth |
| `enable_vpc_endpoints` | `false` (`true` in `prod`) | Provision Interface VPC Endpoints (Bedrock Runtime, ECR, CloudWatch Logs) |
| `agentcore_network_mode` | `"VPC"` | `"VPC"` (private subnets) or `"PUBLIC"` |
| `skip_docker_build` | `false` | Skip local Docker builds during CI synth (or pass `agent_image_uri=<ecr-uri>`) |

**Example — Headless backend-only deployment (no frontend, no ALB):**
```bash
cd infra && npx aws-cdk deploy --all \
  -c project_name=my-agent \
  -c environment=prod \
  -c enable_frontend=false \
  -c enable_alb=false
```

---

## Quick Start

### 1. Use This Template
Click **"Use this template"** on GitHub (or clone this repo), then copy the example env file:
```bash
cp .env.example .env
```

### 2. Install Local Dependencies & Verify
```bash
make install
make frontend-install
make check
```

### 3. Run Locally (No AWS Account Required)
Start the FastAPI agent in local mock mode (`http://localhost:8080`):
```bash
make dev-agent
```
In a second terminal, start the React frontend (`http://localhost:5173`, proxies `/api/*` -> `:8080`):
```bash
cd frontend && npm run dev
```

### 4. Connect the Agent Toolkit for AWS (MCP Server & Skills)
Install the recommended AWS Agent Skills:
```bash
make toolkit-setup
```
Your AI coding assistant automatically picks up the AWS MCP Server from `.mcp.json`, `.vscode/mcp.json`, or `.kiro/settings/mcp.json`. See [`docs/aws-mcp-and-skills.md`](./docs/aws-mcp-and-skills.md) for OAuth vs. SigV4 authentication details.

### 5. Deploy to AWS
Ensure AWS credentials are configured (`aws login` or SSO) and CDK is bootstrapped once per account/region:
```bash
cd infra
npx aws-cdk bootstrap
npx aws-cdk deploy --all -c project_name=my-agent -c environment=dev
```

---

## Enabling GitHub Template Mode

After pushing to GitHub, go to **Settings -> General** on your repository and check **Template repository** so anyone can spin up new AWS AgentCore projects in one click.

## License

MIT — see [`LICENSE`](./LICENSE).
