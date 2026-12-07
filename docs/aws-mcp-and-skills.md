# Agent Toolkit for AWS: MCP Server & Skills Setup

This repository is pre-wired for the official **[Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws)** so AI coding assistants (Claude Code, Kiro, Cursor, VS Code, Codex, Copilot CLI, Devin, etc.) always use current AWS APIs, Well-Architected guidance, and Bedrock AgentCore best practices.

## 1. Pre-configured AWS MCP Server Files

| Client | Config File in Repo | Auth Mode |
| --- | --- | --- |
| Claude Code / Copilot CLI / Generic MCP | [`.mcp.json`](../.mcp.json) | OAuth (`https://aws-mcp.us-east-1.api.aws/mcp?oauth=initialize`) |
| Visual Studio Code | [`.vscode/mcp.json`](../.vscode/mcp.json) | OAuth (`servers` key) |
| Kiro IDE / Kiro CLI | [`.kiro/settings/mcp.json`](../.kiro/settings/mcp.json) | SigV4 via `uvx mcp-proxy-for-aws-cli@latest` |

### Choosing OAuth vs. SigV4

- **Option A — OAuth (Simple, default in `.mcp.json` & `.vscode/mcp.json`)**:
  - No local `uvx` proxy or AWS CLI required.
  - Attach the AWS managed policy to your IAM role/user:
    ```bash
    aws iam attach-role-policy \
      --role-name <YourRoleName> \
      --policy-arn arn:aws:iam::aws:policy/AWSMCPSignInOAuthAccessPolicy
    ```
  - Change `us-east-1` in the URL if you prefer another supported region (`us-west-2`, `eu-central-1`, `eu-west-1`, `eu-west-2`, `ap-southeast-1`, `ap-southeast-2`, `ap-northeast-1`).

- **Option B — SigV4 (Advanced, default in `.kiro/settings/mcp.json`)**:
  - Best for multi-account profile switching, read-only mode, or organizations restricting OAuth sign-in.
  - Prerequisites: AWS CLI `>= 2.32.0` and `uv`.
  - Authenticate with `aws login` (or `aws sso login --profile <name>`).
  - For documentation search & skills discovery **without** AWS credentials, add `--skip-auth` to the `mcp-proxy-for-aws-cli@latest` args.

Reference: [Setting up the AWS MCP Server](https://docs.aws.amazon.com/agent-toolkit/latest/userguide/getting-started-aws-mcp-server.html)

## 2. Installing AWS Agent Skills

Run the included setup script to install the recommended skills for this stack (`amazon-bedrock`, `aws-cdk`, `aws-auth`, `aws-database`, `aws-networking`, `aws-observability`, `aws-security`, `aws-sdk-python-usage`, `aws-well-architected-review`, `writing-agentcore-policy`):

```bash
make toolkit-setup
```

Or install all skills directly via `npx` or the AWS CLI wizard:

```bash
npx skills add aws/agent-toolkit-for-aws/skills
# or
aws configure agent-toolkit
```

Reference: [AWS Agent Toolkit Skills](https://docs.aws.amazon.com/agent-toolkit/latest/userguide/skills.html)

## 3. Persistent Agent Rules

[`AGENTS.md`](../AGENTS.md) and [`CLAUDE.md`](../CLAUDE.md) embed the official AWS Agent Toolkit guardrails:
- Discover and load AWS skills via `aws___search_documentation` + `aws___retrieve_skill` before designing or modifying AWS resources.
- Prefer AWS CDK over direct CLI mutations.
- Never load raw AWS Secrets Manager values into agent context (`aws-secrets-manager` guardrail).
