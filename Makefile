.PHONY: install lint test synth deploy destroy dev-agent frontend-install frontend-build toolkit-setup check

PYTHON ?= .venv/bin/python
PIP ?= .venv/bin/pip
PYTEST ?= .venv/bin/pytest
RUFF ?= .venv/bin/ruff

install:
	python3 -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r infra/requirements.txt -r backend/agent/requirements.txt pytest httpx ruff

lint:
	$(RUFF) check backend infra

test:
	$(PYTEST) backend/tests infra/tests -v

synth:
	cd infra && ../$(PYTHON) -c "from platform_app import build_app; build_app({'skip_docker_build': True}).synth()"

deploy:
	cd infra && npx aws-cdk deploy --all --require-approval broadening

destroy:
	cd infra && npx aws-cdk destroy --all

dev-agent:
	cd backend/agent && LOCAL_MOCK_MODE=true ../../.venv/bin/uvicorn app.main:app --reload --host 0.0.0.0 --port 8080

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

toolkit-setup:
	chmod +x scripts/setup-aws-toolkit.sh && ./scripts/setup-aws-toolkit.sh

check: lint test synth frontend-build
