# Robinhood statement PDF to CSV

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A privacy-first utility that takes a Robinhood monthly-statement PDF, extracts
all pages into a local text file, and converts the portfolio summary into an
Actual Budget-compatible holdings CSV.

Everything runs locally. The utility makes no network requests, uses no AI,
and validates the parsed positions against the statement totals before writing
the CSV.

> [!IMPORTANT]
> This is an early, strict parser for one known Robinhood monthly-statement
> layout. Always review the extracted text and generated CSV before importing.

## Quick start

Requirements:

- Python 3.10 or newer
- A text-based Robinhood monthly-statement PDF

From this repository, create an environment and install the command:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
```

Then pass the PDF directly to it:

```sh
robinhood-statement-to-csv "/path/to/Robinhood statement.pdf"
```

For `Robinhood statement.pdf`, the command creates both files beside the PDF:

- `Robinhood statement-extracted.txt` - text extracted from every PDF page
- `robinhood-holdings-YYYY-MM-DD.csv` - normalized holdings for Actual Budget

The text file is written before parsing. If Robinhood changes the statement
format and CSV generation fails, the complete local extraction remains
available for troubleshooting.

Choose explicit output paths with:

```sh
robinhood-statement-to-csv statement.pdf \
  --text-output statement.txt \
  --output holdings.csv
```

By default, brokerage cash is included as a synthetic `CASH-USD` position so
the CSV reconciles to the total priced portfolio. Omit it with:

```sh
robinhood-statement-to-csv statement.pdf --exclude-cash
```

## Running the Python file directly

PDF extraction needs the pure-Python `pypdf` dependency:

```sh
python3 -m pip install "pypdf>=5,<7"
python3 robinhood_statement_to_csv.py statement.pdf
```

Installing the project as shown in Quick start installs this dependency
automatically.

## Existing copied-text workflow

Text copied with Cmd+C from the entire PDF is still supported. This is useful
as a fallback if a particular PDF's internal text ordering differs from its
visual order:

```sh
robinhood-statement-to-csv statement.txt --output holdings.csv
```

On macOS, text currently on the clipboard can be piped directly:

```sh
pbpaste | robinhood-statement-to-csv - --output holdings.csv
```

## Try the sanitized text example

```sh
robinhood-statement-to-csv examples/sample_statement.txt \
  --output /tmp/sample-holdings.csv
```

No real account or portfolio information is included in the example or tests.

## Import into Actual Budget

1. Open **Investments** and select an off-budget brokerage account.
2. Upload `robinhood-holdings-YYYY-MM-DD.csv`.
3. Review the automatically detected mappings and import preview.

The generated CSV includes the statement end date and headers expected by the
investment importer. See [the output schema](docs/output-schema.md) for field
definitions.

## What the command does

1. Reads every page from the supplied PDF with `pypdf`, preserving the PDF's
   content-stream order (the same order used by Cmd+C).
2. Writes the complete extraction to `<pdf-name>-extracted.txt`.
3. Finds the Robinhood portfolio-summary section in that text.
4. Parses each security and brokerage cash.
5. Reconciles quantity times price, `Total Securities`, and
   `Total Priced Portfolio`.
6. Writes the Actual-compatible CSV only after every check passes.

An unfamiliar layout therefore produces an actionable error instead of a
plausible-looking but incorrect portfolio.

## Supported format and limitations

Version 0.2 targets the English, US-dollar Robinhood monthly-statement layout
containing these labels:

- `Securities Held in Account`
- `Estimated Yield`
- `Total Securities`
- `Brokerage Cash Balance`
- `Total Priced Portfolio`

It supports repeated page headers, multiline security descriptions,
fractional shares, comma-separated numbers, PDF page breaks, and parenthesized
negative values.

The PDF must contain selectable text. An image-only scan cannot be parsed until
it has been processed with local OCR. The portfolio summary does not provide
average purchase price or cost basis, so `Cost Basis` is intentionally blank.

## Privacy

Statements can contain names, addresses, account numbers, and complete
portfolio information. PDF extraction and parsing happen only on your machine.
No statement data is uploaded or sent over the network.

Never commit a real PDF, extracted text, or generated CSV. The provided
`.gitignore` excludes those common private artifacts. When reporting a parsing
problem, replace every personal value and real position with internally
consistent fake data. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Development

Install the checkout and run the complete test suite:

```sh
python3 -m pip install -e ".[dev]"
make check
```

Contributions are welcome, especially sanitized fixtures for statement-layout
changes. Please read [CONTRIBUTING.md](CONTRIBUTING.md),
[SECURITY.md](SECURITY.md), and the [code of conduct](CODE_OF_CONDUCT.md).

## Disclaimer

This project is unaffiliated with Robinhood Markets, Inc. Robinhood statement
formats may change. Review generated data before importing it into financial
software. This utility is not financial or tax advice.
