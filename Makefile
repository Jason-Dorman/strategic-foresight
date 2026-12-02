# Foresight Engine developer commands. Keep in sync with the Commands table in CLAUDE.md.
# Targets for later build steps (ingest, daily, evaluate, seed-demo, openapi, smoke) are added by
# the steps that implement them (docs/BUILD-PLAN.md).

.DEFAULT_GOAL := help
SHELL := /bin/bash

UV ?= uv
RUN := $(UV) run --locked
# The web app pins its own Node runtime (package.json devEngines), which pnpm installs.
WEB := pnpm --dir apps/web

# pytest exits with 5 when a selection collects no tests (e.g. an empty tests/unit).
PYTEST_EXIT_NO_TESTS := 5

.PHONY: help setup check fmt fmt-check lint typecheck test test-unit test-integration \
	web-deps web-check web-lint web-typecheck web-test dev dev-down migrate

help: ## List available targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  %-18s %s\n", $$1, $$2}'

setup: ## Install the locked toolchains (Python and web) and the git pre-commit hooks
	$(UV) sync --locked
	$(WEB) install --frozen-lockfile
	$(RUN) pre-commit install

check: fmt-check lint typecheck test web-check ## Run every quality gate (CI runs exactly this)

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

test-integration: ## Run tests marked integration (real PostgreSQL: throwaway container or TEST_DATABASE_URL)
	$(RUN) pytest -m integration || [ $$? -eq $(PYTEST_EXIT_NO_TESTS) ]

web-deps: ## Install the locked web dependencies and the pinned Node runtime
	$(WEB) install --frozen-lockfile

web-check: web-lint web-typecheck web-test ## Web gates: ESLint, strict TypeScript, Vitest

web-lint: web-deps ## ESLint (Next.js rules) with no warnings allowed
	$(WEB) run lint

web-typecheck: web-deps ## Strict TypeScript over the web app
	$(WEB) run typecheck

web-test: web-deps ## Vitest unit and component tests
	$(WEB) run test

dev: web-deps ## Start PostgreSQL, the API, the worker and the web app (Ctrl-C stops them)
	tools/dev.sh

dev-down: ## Stop the local PostgreSQL container (its data volume is kept)
	docker compose down

migrate: ## Apply Alembic migrations to the configured database (make dev starts it and migrates)
	$(RUN) foresight-migrate upgrade head
