.PHONY: up down test lint migrate seed eval redteam

up:
	docker compose up --build

down:
	docker compose down

test:
	uv run pytest --cov=engine --cov-branch --cov-report=term-missing

lint:
	uv run ruff check .

migrate:
	uv run python -m migrations.runner migrate

seed:
	uv run python -m migrations.runner seed

eval:
	uv run python -m evals.runner --arm deterministic --split all --out evals/results/latest.json

redteam:
	@echo "Promptfoo OWASP red-team harness lands in Phase 3."
