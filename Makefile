.PHONY: dev test lint migrate format check up down logs

# --- Docker ---
up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

# --- Backend (run inside backend container or local venv) ---
dev:
	cd backend && uvicorn main:app --reload --host 0.0.0.0 --port 8000

test:
	cd backend && python -m pytest tests/ -v

test-unit:
	cd backend && python -m pytest tests/unit/ -v

test-integration:
	cd backend && python -m pytest tests/integration/ -v

lint:
	cd backend && ruff check . && mypy --strict .

format:
	cd backend && black . && isort .

check:
	cd backend && black --check . && isort --check . && ruff check . && mypy --strict .

migrate:
	cd backend && alembic upgrade head

migrate-down:
	cd backend && alembic downgrade -1

# --- Frontend ---
frontend-dev:
	cd frontend && npm run dev

frontend-lint:
	cd frontend && npm run lint

frontend-build:
	cd frontend && npm run build
