.PHONY: install test lint fmt check check-dsl

install:
	python -m pip install -e '.[dev]'

test:
	python -m pytest

lint:
	python -m ruff check src tests

fmt:
	python -m ruff format src tests

check: lint test

check-dsl:
	python -m drc.cli check $(FILE)
