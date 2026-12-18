# Common tasks. Run `make help` for the list. Needs uv and bun.
.DEFAULT_GOAL := help
.PHONY: help run setup install dev test test-live lint fmt build docker prices eval

help: ## Show this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

run: ## Run ServeCheck on this machine and open it in your browser
	./run.sh

setup: ## Enter your API keys, save them to .env and check them
	cd backend && uv run servecheck setup

install: ## Install backend and frontend dependencies
	cd backend && uv sync --all-extras
	cd frontend && bun install

dev: ## Run the API and the Vite dev server together
	./dev.sh

test: ## Run backend and frontend tests (coverage gate included)
	cd backend && uv run pytest --cov=servecheck
	cd frontend && bun run test

test-live: ## Query the real price APIs (providers without keys are skipped)
	cd backend && uv run pytest -m live -rs -o addopts=""

lint: ## Check formatting, lint and types without changing files
	cd backend && uv run ruff format --check . && uv run ruff check . && uv run mypy
	cd frontend && bun run format:check && bun run lint && bun run typecheck

fmt: ## Format and auto-fix
	cd backend && uv run ruff format . && uv run ruff check --fix .
	cd frontend && bun run format

build: ## Build the frontend into frontend/dist (served by the API when present)
	cd frontend && bun run build

docker: ## Build the container image
	docker build -t servecheck .

prices: ## Fetch GPU prices now and show each provider's status
	cd backend && uv run servecheck prices refresh

eval: ## Score estimates against ServeRoofline-Bench runs the model never saw
	cd backend && uv run python scripts/eval_bench.py
