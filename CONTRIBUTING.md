# Contributing

Thanks for helping make the converter safer and more useful.

## Privacy comes first

Never submit real brokerage statements, generated portfolio CSVs, account
numbers, names, addresses, tax identifiers, balances, or positions.

To report a format change, create the smallest synthetic fixture that still
reproduces the problem. Replace every value with fake data and make the fake
arithmetic internally consistent so the reconciliation checks remain useful.

## Development setup

The converter supports Python 3.10 or newer. Its PDF workflow uses the
pure-Python `pypdf` package declared in `pyproject.toml`.

```sh
git clone YOUR_FORK_URL
cd robinhood-statement-to-csv
python3 -m pip install -e ".[dev]"
python3 -m unittest discover -s tests -v
```

You can also install the checkout in an isolated environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install ".[dev]"
robinhood-statement-to-csv /path/to/statement.pdf
```

## Making parser changes

1. Add a sanitized test demonstrating the changed layout.
2. Keep parsing deterministic and local; do not add network calls.
3. Preserve exact decimal arithmetic for quantities and money.
4. Keep fail-closed validation and actionable errors.
5. Update the supported-format documentation and changelog when appropriate.
6. Run `make check` before opening a pull request.

Avoid broad or permissive regular expressions that can silently assign values
to the wrong columns. A new unsupported row should fail rather than be skipped.

## Pull requests

Keep changes focused and explain which sanitized layout variation they cover.
By contributing, you agree that your contribution is licensed under the MIT
License included with this repository.
