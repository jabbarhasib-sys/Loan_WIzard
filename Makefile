.PHONY: install test lint schemas types typecheck check up down

install:
	cd backend && pip install -e ".[dev]"

test:
	cd backend && pytest

lint:
	cd backend && ruff check . && ruff format --check .

schemas:
	cd backend && python ../scripts/export_schemas.py

types: schemas
	cd frontend && npm run gen:types

typecheck:
	cd frontend && npm run typecheck

check: lint test typecheck

up:
	docker compose up --build

down:
	docker compose down
