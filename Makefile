# Quorum (RMS) task runner. Requires: uv, GNU make, Node.js LTS.
BACKEND := backend
WEB := web

.PHONY: setup test lint fmt cov dev api-types e2e build

setup:
	cd $(BACKEND) && uv sync
	cd $(WEB) && npm ci && npx playwright install chromium

test:
	cd $(BACKEND) && uv run pytest
	cd $(WEB) && npx vitest run

cov:
	cd $(BACKEND) && uv run pytest --cov=quorum --cov-report=term-missing

lint:
	cd $(BACKEND) && uv run ruff check src tests ../scripts && uv run ruff format --check src tests ../scripts && uv run mypy
	cd $(WEB) && npm run typecheck && npx eslint .

fmt:
	cd $(BACKEND) && uv run ruff format src tests ../scripts && uv run ruff check --fix src tests ../scripts

api-types:
	cd $(BACKEND) && uv run python ../scripts/export_openapi.py ../web/openapi.json
	cd $(WEB) && npx openapi-typescript openapi.json -o src/api/schema.d.ts

build:
	cd $(WEB) && npm run build

e2e:
	cd $(WEB) && npx playwright test

dev:
	python scripts/dev.py
