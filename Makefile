.PHONY: run test benchmark seed clean

PYTHON ?= .venv/Scripts/python.exe

run:
	docker compose up --build

test:
	$(PYTHON) -m pytest

benchmark:
	$(PYTHON) benchmarks/run_benchmark.py

seed:
	$(PYTHON) -c "from src.main import initialize_database_and_seed; initialize_database_and_seed(); print('Seeded successfully')"

clean:
	rm -rf .pytest_cache __pycache__ voxguard.db voxguard.db-wal voxguard.db-shm
