.PHONY: setup check test lint web web-check e2e db serve migration stop

TEST_DB = postgresql+asyncpg://pevok@127.0.0.1:55441/pevok_test

setup: ## Install everything and make a private .env
	./scripts/setup.sh

check: lint test web-check ## Everything that must pass before a commit

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy

test: ## Run all tests against a throwaway database
	PEVOK_DB_PASSWORD=unused docker compose --profile test up -d --wait test-db
	PEVOK_TEST_DATABASE_URL=$(TEST_DB) uv run pytest

web: ## Build the pages into web/dist
	npm --prefix web run build

web-check:
	npm --prefix web run check

e2e: web ## Take real interviews in a real browser
	PEVOK_DB_PASSWORD=unused docker compose --profile test up -d --wait test-db
	PEVOK_DATABASE_URL=$(TEST_DB) PEVOK_SECRET_KEY=only-for-tests-only-for-tests-only uv run alembic upgrade head
	PEVOK_TEST_DATABASE_URL=$(TEST_DB) npm --prefix web run e2e

db: ## Start the development database and bring its tables up to date
	docker compose up -d --wait db
	uv run alembic upgrade head

serve: db web ## Start Pevok on http://127.0.0.1:8700
	uv run pevok serve

migration: db ## Write a table change: make migration name="add invites"
	uv run alembic revision --autogenerate -m "$(name)"
	@echo "Read the new file in migrations/versions, then run: make db"

stop: ## Stop the databases and keep the data
	PEVOK_DB_PASSWORD=unused docker compose --profile test stop
