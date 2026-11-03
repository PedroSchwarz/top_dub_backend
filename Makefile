.PHONY: install dev run test lint format docker

install:
	uv sync

dev:
	uv run fastapi dev app/main.py

run:
	uv run fastapi run app/main.py

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

docker:
	docker compose up --build
