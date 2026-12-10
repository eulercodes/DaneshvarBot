.PHONY: install run test lint format assets doctor

install:
	pip install -r requirements-dev.txt

run:
	python -m bot

test:
	python -m pytest -q

lint:
	ruff check . && ruff format --check .

format:
	ruff check . --fix && ruff format .

assets:
	python scripts/make_assets.py

# Usage: make doctor SHEET="https://docs.google.com/spreadsheets/d/..."
doctor:
	python -m bot.doctor "$(SHEET)"
