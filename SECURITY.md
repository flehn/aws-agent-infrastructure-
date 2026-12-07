# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in this template (such as an overly permissive IAM policy, misconfigured WAF/CloudFront/Cognito rule, or secret exposure), please report it responsibly:

- **Do not** open a public GitHub issue for unpatched security vulnerabilities.
- Use GitHub's **Private Vulnerability Reporting** (Security -> Advisories -> Report a vulnerability) on this repository, or contact the repository maintainers directly.

## Security Defaults in This Template

- **Private S3 + CloudFront OAC**: Frontend assets are never publicly accessible via S3.
- **Least-Privilege IAM**: AgentCore execution roles are scoped to specific Bedrock model ARNs, DynamoDB tables, and CloudWatch log groups.
- **Cognito JWT Auth**: AgentCore Runtime and optional ALB BFF validate Cognito OIDC JWTs.
- **WAFv2 Protection**: AWS Managed Rules and rate-limiting are enabled by default when `enable_waf=true`.
- **No Committed Secrets**: `.gitignore` blocks `.env` and key files; `AGENTS.md` enforces AWS Secrets Manager guardrails.
