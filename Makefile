.PHONY: up down logs ingest eval lint test fmt

COMPOSE_FILE := infra/docker-compose.yml

up:
	docker compose -f $(COMPOSE_FILE) up -d --build

down:
	docker compose -f $(COMPOSE_FILE) down

logs:
	docker compose -f $(COMPOSE_FILE) logs -f

ingest:
	uv run --project apps/ai python scripts/ingest.py

eval:
	uv run --project apps/ai python eval/run_eval.py --mode vector

lint:
	uv run --project apps/ai ruff check apps/ai scripts eval
	uv run --project apps/ai mypy apps/ai/app scripts eval

fmt:
	uv run --project apps/ai ruff format apps/ai scripts eval
	uv run --project apps/ai ruff check --fix apps/ai scripts eval

test:
	uv run --project apps/ai pytest apps/ai/tests -v
