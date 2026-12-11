.PHONY: install run test lint format assets doctor

install:
	pip install -r requirements-dev.txt

run:
	python -m bot

# Needs DATABASE_URL_TEST, e.g. postgresql://daneshvar:test@localhost/daneshvar_test
test:
	python -m pytest -q

lint:
	ruff check . && ruff format --check .

format:
	ruff check . --fix && ruff format .

assets:
	python scripts/make_assets.py
	python scripts/make_social.py

doctor:
	python -m bot.doctor
