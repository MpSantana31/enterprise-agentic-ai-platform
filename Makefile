.PHONY: validate-golden split-golden test

split-golden:
	python3 scripts/split_golden.py

validate-golden:
	python3 scripts/validate_golden.py

test:
	pytest -q
