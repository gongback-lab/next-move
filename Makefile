.PHONY: test replay records demo
test:
	PYTHONPATH=src python3 -m pytest -q
replay:
	PYTHONPATH=src python3 -m nextmove.cli replay --all
records:
	PYTHONPATH=src python3 scripts/reference_run.py
demo:
	PYTHONPATH=src python3 scripts/personalization_demo.py
