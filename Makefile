.PHONY: run serve test test-full lint typecheck bench lock clean

PYTHON ?= python

run:
	$(PYTHON) -m yieldforge.cli.main

serve:
	$(PYTHON) -m uvicorn yieldforge.api.app:app --host 127.0.0.1 --port 8000 --workers 1

test:
	$(PYTHON) -m pytest tests/unit tests/golden tests/invariants

test-full:
	$(PYTHON) -m pytest

lint:
	$(PYTHON) -m ruff check src tests
	$(PYTHON) -m ruff format --check src tests

typecheck:
	$(PYTHON) -m mypy --strict src tests

bench:
	$(PYTHON) benchmarks/bench_engine.py

lock:
	pip-compile --allow-unsafe --generate-hashes --extra=dev -o requirements.lock pyproject.toml

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage out/
