.PHONY: install lint test synth deploy destroy frontend-install frontend-build toolkit-setup check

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
	cd infra && ../$(PYTHON) -c "import aws_cdk as cdk; from platform_app import build_app; build_app({'agent_image_uri': '123456789012.dkr.ecr.us-east-1.amazonaws.com/agent:latest', 'bff_image_uri': '123456789012.dkr.ecr.us-east-1.amazonaws.com/bff:latest'}, env=cdk.Environment(account='123456789012', region='us-east-1')).synth()"

deploy:
	cd infra && npx aws-cdk deploy --all --require-approval broadening

destroy:
	cd infra && npx aws-cdk destroy --all

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

toolkit-setup:
	chmod +x scripts/setup-aws-toolkit.sh && ./scripts/setup-aws-toolkit.sh

check: lint test synth frontend-build
