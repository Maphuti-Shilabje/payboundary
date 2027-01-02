.PHONY: up down test lint migrate seed eval eval-heldout redteam web-lint web-build check-stack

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

eval-heldout:
	uv run python -m evals.runner --arm arm3_cached_tiered --split held_out --check-gates --out evals/results/held_out.json

redteam:
	uv run python -m redteam.runner --out evals/results/redteam.json

web-lint:
	cd web && npm run lint

web-build:
	cd web && npm run build

check-stack:
	uv run python scripts/check_stack.py
