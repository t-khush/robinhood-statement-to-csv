# Robinhood statement text to CSV

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A small, privacy-first utility that converts text copied from a Robinhood
monthly brokerage statement into an Actual Budget-compatible holdings CSV.

The converter runs locally, has no runtime dependencies, makes no network
requests, and does not use AI. It validates the parsed positions against the
statement totals before writing anything.

> [!IMPORTANT]
> This is an early, strict parser for one known Robinhood monthly-statement
> layout. Always review the generated CSV before importing it.

## Quick start

Requirements:

- Python 3.10 or newer
- A Robinhood monthly statement whose PDF text can be selected and copied

Save the copied text as `statement.txt`, then run:

```sh
python3 robinhood_statement_to_csv.py statement.txt
```

The output is written beside the input as
`robinhood-holdings-YYYY-MM-DD.csv`. Choose another path with:

```sh
python3 robinhood_statement_to_csv.py statement.txt --output holdings.csv
```

On macOS, convert text currently on the clipboard without saving it first:

```sh
pbpaste | python3 robinhood_statement_to_csv.py - --output holdings.csv
```

By default, brokerage cash is included as a synthetic `CASH-USD` position so
the CSV reconciles to the total priced portfolio. Omit it with:

```sh
python3 robinhood_statement_to_csv.py statement.txt --exclude-cash
```

## Installation as a command

The single Python file works without installation. To make the
`robinhood-statement-to-csv` command available in your current Python
environment, install the checkout:

```sh
python3 -m pip install .
robinhood-statement-to-csv statement.txt --output holdings.csv
```

## Try the sanitized example

```sh
python3 robinhood_statement_to_csv.py examples/sample_statement.txt \
  --output /tmp/sample-holdings.csv
```

No real account or portfolio information is included in the example or tests.

## Import into Actual Budget

1. Open **Investments** and select an off-budget brokerage account.
2. Use the statement end date printed by the converter.
3. Upload the generated CSV.
4. Review the detected mappings and import preview.

The generated headers match the investment importer directly. See
[the output schema](docs/output-schema.md) for field definitions.

## Safety checks

The converter refuses to write a CSV unless:

- It finds the statement period and portfolio-summary section.
- Every holding matches the supported row structure.
- Every quantity multiplied by price matches the displayed market value.
- Parsed holdings reconcile to `Total Securities`.
- Securities plus brokerage cash reconcile to `Total Priced Portfolio`.

This fail-closed behavior is intentional: an unfamiliar format should produce
an actionable error instead of a plausible-looking but incorrect portfolio.

## Supported format and limitations

Version 0.1 targets the English, US-dollar Robinhood monthly-statement layout
containing these labels:

- `Securities Held in Account`
- `Estimated Yield`
- `Total Securities`
- `Brokerage Cash Balance`
- `Total Priced Portfolio`

It supports repeated page headers, multiline security descriptions,
fractional shares, comma-separated numbers, and parenthesized negative values.

The portfolio summary does not provide average purchase price or cost basis,
so `Cost Basis` is intentionally blank. The utility parses copied text; it
does not extract text directly from PDFs or download statements from Robinhood.

## Privacy

Statements can contain names, addresses, account numbers, and complete
portfolio information. Never commit real statement text or generated CSVs.
The provided `.gitignore` excludes common local inputs and all CSV files.

When reporting a parsing problem, replace every personal value and real
position with internally consistent fake data. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Development

Run the test suite:

```sh
python3 -m unittest discover -s tests -v
```

Or use the convenience target:

```sh
make check
```

Contributions are welcome, especially sanitized fixtures for statement-layout
changes. Please read [CONTRIBUTING.md](CONTRIBUTING.md),
[SECURITY.md](SECURITY.md), and the [code of conduct](CODE_OF_CONDUCT.md).

## Disclaimer

This project is unaffiliated with Robinhood Markets, Inc. Robinhood statement
formats may change. Review generated data before importing it into financial
software. This utility is not financial or tax advice.
