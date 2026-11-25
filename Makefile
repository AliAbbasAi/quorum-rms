# Quorum (RMS) task runner. Requires: uv, GNU make.
BACKEND := backend

.PHONY: setup test lint fmt cov

setup:
	cd $(BACKEND) && uv sync

test:
	cd $(BACKEND) && uv run pytest

cov:
	cd $(BACKEND) && uv run pytest --cov=quorum --cov-report=term-missing

lint:
	cd $(BACKEND) && uv run ruff check src tests ../scripts && uv run ruff format --check src tests ../scripts && uv run mypy

fmt:
	cd $(BACKEND) && uv run ruff format src tests ../scripts && uv run ruff check --fix src tests ../scripts
