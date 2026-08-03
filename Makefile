.PHONY: check install lint sample test

install:
	python3 -m pip install -e '.[dev]'

check: lint test
	python3 -m compileall -q robinhood_statement_to_csv.py tests

lint:
	ruff format --check robinhood_statement_to_csv.py tests
	ruff check robinhood_statement_to_csv.py tests

test:
	PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v

sample:
	python3 robinhood_statement_to_csv.py examples/sample_statement.txt \
		--output /tmp/sample-holdings.csv
