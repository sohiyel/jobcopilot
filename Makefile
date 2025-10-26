SHELL := /bin/bash
VENV := .venv
PYTHON := python3
PIP := $(VENV)/bin/pip
PYTHON_BIN := $(VENV)/bin/python
BACKEND_DIR := backend
FRONTEND_DIR := frontend
COMPOSE_FILE := infra/compose/docker-compose.dev.yml

.DEFAULT_GOAL := help

$(VENV)/bin/activate:
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r $(BACKEND_DIR)/requirements-dev.txt
	$(VENV)/bin/pre-commit install
	cd $(FRONTEND_DIR) && npm install

.PHONY: help
help:
	@echo "Available targets:"
	@grep -E '^[a-zA-Z0-9_.\\-]+:.*##' Makefile \
	| sed 's/\\\:/:/g' \
	| awk 'BEGIN {FS = ":.*##"} {printf "  %-20s %s\n", $$1, $$2}'

.PHONY: setup
setup: $(VENV)/bin/activate ## Create venv, install backend/frontend deps, set up pre-commit hooks
	@echo "✓ Virtual environment created and dependencies installed"
	@if [ ! -f .env ]; then \
		echo "Creating .env file from .env.example..."; \
		cp .env.example .env; \
		echo "✓ .env file created - please update with your configuration"; \
	else \
		echo "✓ .env file already exists"; \
	fi
	@echo ""
	@echo "Setup complete! Next steps:"
	@echo "  1. Update .env with your configuration (API keys, etc.)"
	@echo "  2. Run 'make up' to start the Docker stack"
	@echo "  3. Run 'make migrate' to initialize the database"
	@echo "  4. Run 'make dev' to start the full stack"

.PHONY: dev
dev: ## Launch the full stack (backend + frontend + databases) via Docker Compose
	@if [ -f .env ]; then \
		docker compose --env-file .env -f $(COMPOSE_FILE) up --build; \
	else \
		docker compose -f $(COMPOSE_FILE) up --build; \
	fi

.PHONY: dev-backend
dev-backend: ## Run backend dev server locally (requires databases running)
	@echo "Starting backend dev server..."
	@export CONFIG_PATH=$${CONFIG_PATH:-config.yaml}; \
	export PYTHONPATH=.:$(BACKEND_DIR); \
	$(VENV)/bin/uvicorn backend.app.main:app --reload --host 0.0.0.0 --port 8001

.PHONY: dev-frontend
dev-frontend: ## Run frontend dev server locally
	@echo "Starting frontend dev server..."
	cd $(FRONTEND_DIR) && npm run dev

.PHONY: fmt
fmt: fmt\:backend fmt\:frontend ## Format all code

.PHONY: fmt\:backend
fmt\:backend: ## Format backend code with ruff
	$(VENV)/bin/ruff format $(BACKEND_DIR)
	$(VENV)/bin/ruff check --fix $(BACKEND_DIR)

.PHONY: fmt\:frontend
fmt\:frontend: ## Format frontend code with Prettier
	cd $(FRONTEND_DIR) && npm run format || true

.PHONY: lint
lint: lint\:backend lint\:frontend ## Run all linters

.PHONY: lint\:backend
lint\:backend: ## Lint backend with ruff
	$(VENV)/bin/ruff check $(BACKEND_DIR)

.PHONY: lint\:frontend
lint\:frontend: ## Lint frontend with ESLint
	cd $(FRONTEND_DIR) && npm run lint

.PHONY: test
test: test\:backend test\:frontend ## Run backend and frontend tests

.PHONY: test\:backend
test\:backend: ## Run backend tests with pytest
	$(VENV)/bin/pytest $(BACKEND_DIR) --cov=$(BACKEND_DIR) --cov-report=term-missing

.PHONY: test\:backend\:unit
test\:backend\:unit: ## Run backend unit tests only (excludes API integration tests)
	$(VENV)/bin/pytest $(BACKEND_DIR) --ignore=$(BACKEND_DIR)/tests/api --cov=$(BACKEND_DIR) --cov-report=term-missing

.PHONY: test\:backend\:integration
test\:backend\:integration: ## Run backend API integration tests only (requires DB and API keys)
	@echo "Running API integration tests (requires docker-compose DB and valid OPENAI_API_KEY)..."
	$(VENV)/bin/pytest $(BACKEND_DIR)/tests/api $(BACKEND_DIR)/tests/integration --cov=$(BACKEND_DIR) --cov-report=term-missing -v

.PHONY: test\:frontend
test\:frontend: ## Run frontend tests with Vitest
	cd $(FRONTEND_DIR) && npm run test

.PHONY: build
build: build\:backend build\:frontend ## Build backend/frontend artifacts

.PHONY: build\:backend
build\:backend: ## Placeholder backend build (Docker image in later steps)
	@echo "[build:backend] TODO: add Docker build after service implementation"

.PHONY: build\:frontend
build\:frontend: ## Build frontend assets with Vite
	cd $(FRONTEND_DIR) && npm run build

.PHONY: up
up: ## Start docker-compose stack in detached mode
	@if [ -f .env ]; then \
		docker compose --env-file .env -f $(COMPOSE_FILE) up -d; \
	else \
		docker compose -f $(COMPOSE_FILE) up -d; \
	fi

.PHONY: down
down: ## Stop docker-compose stack and remove containers
	@if [ -f .env ]; then \
		docker compose --env-file .env -f $(COMPOSE_FILE) down; \
	else \
		docker compose -f $(COMPOSE_FILE) down; \
	fi

.PHONY: migrate
migrate: ## Run database migrations
	@echo "Running database migrations..."
	@export DATABASE_URL=$${DATABASE_URL:-postgresql+asyncpg://postgres:postgres@localhost:5432/agent}; \
	cd $(BACKEND_DIR) && ../$(VENV)/bin/python -m alembic upgrade head

.PHONY: eval
eval: ## Placeholder for evaluation suite
	@echo "[eval] TODO: add evaluation suite"

.PHONY: docs
docs: ## Placeholder for documentation build
	@echo "[docs] TODO: add documentation build"

.PHONY: clean
clean: ## Remove build artifacts and caches
	rm -rf $(VENV)
	rm -rf $(FRONTEND_DIR)/node_modules
	rm -rf $(FRONTEND_DIR)/dist
	find $(BACKEND_DIR) -type d -name '__pycache__' -prune -exec rm -rf {} +

.PHONY: release
release: ## Placeholder release automation
	@echo "[release] TODO: add release automation"

.PHONY: ci
ci: lint test\:backend\:unit test\:frontend build ## Composite CI target (unit tests only, skip integration tests requiring infrastructure)
