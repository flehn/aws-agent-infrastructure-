# Contributing

Contributions are welcome! This repository is designed to be a clean, well-tested public GitHub template for scalable AWS systems powered by Amazon Bedrock AgentCore.

## Development Workflow

1. Fork the repository and create a feature branch (`git checkout -b feat/my-improvement`).
2. Set up the local environment:
   ```bash
   make install
   ```
3. Make your changes and add/update tests in `infra/tests/` or `backend/tests/`.
4. Verify linting, tests, CDK synth, and frontend build:
   ```bash
   make check
   ```
5. Open a Pull Request describing the motivation, architecture impact, and verification steps.

## Guidelines

- Keep infrastructure modular and feature-flagged via `infra/config.py`.
- Follow least-privilege IAM principles for all new roles and policies.
- Never commit real AWS account IDs, secrets, or `.env` files.
- Keep the starter agent in `backend/agent/` framework-agnostic so users can easily swap in Strands Agents, LangGraph, CrewAI, or custom runtimes.
