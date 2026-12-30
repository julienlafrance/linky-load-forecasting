# Common targets: install, demo, test, lint, clean.
.DEFAULT_GOAL := help

.PHONY: help install demo figure test lint clean

help:    ## List the targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## Create the environment and install the project
	uv sync --locked

demo:    ## Start from an empty database and run every step on a synthetic household (needs Docker)
	docker compose --profile jobs down --volumes
	docker compose up --build --wait db api webapp
	docker compose run --rm jobs linky demo
	@echo "web page: http://localhost:$${WEBAPP_PORT:-8501}   API: http://localhost:$${API_PORT:-8000}/docs"

figure:  ## Redraw docs/forecast.png from the synthetic household
	uv run python docs/make_figure.py

test:    ## Run the tests (the SQL and API tests start a PostgreSQL container)
	uv run pytest

lint:    ## Static checks
	uv run ruff check .
	uv run ruff format --check .

clean:   ## Delete the containers, their data, the image and the local environment
	docker compose --profile jobs down --volumes
	docker image rm --force linky-forecast
	rm -rf .venv .pytest_cache .ruff_cache
