#!/usr/bin/env bash
set -euo pipefail

# Installs recommended AWS Agent Toolkit skills from aws/agent-toolkit-for-aws
# Docs: https://docs.aws.amazon.com/agent-toolkit/latest/userguide/skills.html

SKILLS=(
  "amazon-bedrock"
  "aws-cdk"
  "aws-auth"
  "aws-database"
  "aws-networking"
  "aws-observability"
  "aws-security"
  "aws-sdk-python-usage"
  "aws-well-architected-review"
  "writing-agentcore-policy"
)

echo "==> Installing recommended Agent Toolkit for AWS skills..."
if ! command -v npx >/dev/null 2>&1; then
  echo "Error: npx is required (Node.js 18+)." >&2
  exit 1
fi

for skill in "${SKILLS[@]}"; do
  echo "  -> Installing skill: ${skill}"
  npx --yes skills add aws/agent-toolkit-for-aws/skills --skill "${skill}" "$@" || {
    echo "  [warn] Could not install skill '${skill}' (it may require a newer CLI or different target agent flag)."
  }
done

echo ""
echo "==> Done! Next steps:"
echo "  1. Configure AWS MCP Server (already pre-wired in .mcp.json, .vscode/mcp.json, .kiro/settings/mcp.json)."
echo "  2. For OAuth auth, ensure your IAM principal has arn:aws:iam::aws:policy/AWSMCPSignInOAuthAccessPolicy."
echo "  3. For SigV4 auth (multi-account / read-only mode), run: aws login"
echo "  4. Optional AWS CLI interactive setup wizard: aws configure agent-toolkit"
