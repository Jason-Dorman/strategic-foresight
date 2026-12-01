# Foresight Engine developer commands. Keep in sync with the Commands table in CLAUDE.md.
# Targets for later build steps (dev, migrate, ingest, daily, evaluate, seed-demo, openapi, smoke)
# are added by the steps that implement them (docs/BUILD-PLAN.md).

.DEFAULT_GOAL := help
SHELL := /bin/bash

UV ?= uv
RUN := $(UV) run --locked

# pytest exits with 5 when a selection collects no tests (e.g. no integration tests before S03).
PYTEST_EXIT_NO_TESTS := 5

.PHONY: help setup check fmt fmt-check lint typecheck test test-unit test-integration

help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-18s %s\n", $$1, $$2}'

setup: ## Install the locked toolchain and the git pre-commit hooks
	$(UV) sync --locked
	$(RUN) pre-commit install

check: fmt-check lint typecheck test ## Run every quality gate (CI runs exactly this)

fmt: ## Apply formatting and import sorting
	$(RUN) ruff check --select I --fix .
	$(RUN) ruff format .

fmt-check: ## Fail if any file needs formatting
	$(RUN) ruff format --check .

lint: ## Ruff lint (incl. complexity <= 10) and import-layer contracts (ADR-0001)
	$(RUN) ruff check .
	$(RUN) lint-imports

typecheck: ## Strict mypy over src, tests and tools
	$(RUN) mypy

test: ## Run the whole test suite
	$(RUN) pytest

test-unit: ## Run unit tests only (no database, no network)
	$(RUN) pytest tests/unit || [ $$? -eq $(PYTEST_EXIT_NO_TESTS) ]

test-integration: ## Run tests marked integration (real PostgreSQL, ADR-0004)
	$(RUN) pytest -m integration || [ $$? -eq $(PYTEST_EXIT_NO_TESTS) ]
