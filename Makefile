PY ?= python3

.PHONY: check test dev clean

check:
	$(PY) -m pytest -q

test: check

dev:
	$(PY) -m uvicorn sop.main:app --reload --port 8021

clean:
	rm -f sop_form.db .pytest_cache -r
