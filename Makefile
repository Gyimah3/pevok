.PHONY: setup check test lint db serve migration stop

TEST_DB = postgresql+asyncpg://pevok@127.0.0.1:55441/pevok_test

setup: ## Install everything and make a private .env
	./scripts/setup.sh

check: lint test ## Everything that must pass before a commit

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

test: ## Run all tests against a throwaway database
	PEVOK_DB_PASSWORD=unused docker compose --profile test up -d --wait test-db
	PEVOK_TEST_DATABASE_URL=$(TEST_DB) uv run pytest

db: ## Start the development database and bring its tables up to date
	docker compose up -d --wait db
	uv run alembic upgrade head

serve: db ## Start Pevok on http://127.0.0.1:8700
	uv run pevok serve

migration: db ## Write a table change: make migration name="add invites"
	uv run alembic revision --autogenerate -m "$(name)"
	@echo "Read the new file in migrations/versions, then run: make db"

stop: ## Stop the databases and keep the data
	PEVOK_DB_PASSWORD=unused docker compose --profile test stop
