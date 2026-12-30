PYTHON ?= .venv/bin/python
PYTEST ?= .venv/bin/pytest

.PHONY: db-up db-down ingest api validate-golden split-golden eval baseline test

db-up:
	docker compose up -d

db-down:
	docker compose down

ingest:
	$(PYTHON) -m app.ingest

api:
	$(PYTHON) -m uvicorn app.main:app --port 8000

split-golden:
	$(PYTHON) scripts/split_golden.py

validate-golden:
	$(PYTHON) scripts/validate_golden.py

eval:
	$(PYTEST) -q -m eval

baseline:
	$(PYTHON) eval/harness.py --refresh --freeze-baseline

test:
	$(PYTEST) -q
