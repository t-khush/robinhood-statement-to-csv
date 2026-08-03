#!/usr/bin/env python3
"""Convert copied Robinhood monthly-statement text into a holdings CSV.

This utility uses only the Python standard library. It does not read PDFs,
contact Robinhood, or send statement contents over the network.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from io import StringIO
from pathlib import Path
from typing import Literal


VERSION = "0.1.0"
MONEY_TOLERANCE = Decimal("0.011")
STATEMENT_PERIOD_PATTERN = re.compile(
    r"^(?P<start>\d{2}/\d{2}/\d{4}) to (?P<end>\d{2}/\d{2}/\d{4})$"
)
HOLDINGS_HEADER_PREFIX = "Securities Held in Account Sym/Cusip"
HOLDING_PATTERN = re.compile(
    r"^Estimated Yield:\s*(?P<dividend_yield>[\d.]+)%\s+"
    r"(?P<symbol>\S+)\s+"
    r"(?P<account_type>Cash|Margin)\s+"
    r"(?P<quantity>[\d,.()-]+)\s+"
    r"\$(?P<price>[\d,.()-]+)\s+"
    r"\$(?P<market_value>[\d,.()-]+)\s+"
    r"\$(?P<estimated_annual_dividend>[\d,.()-]+)\s+"
    r"(?P<portfolio_percent>[\d.]+)%$"
)
TOTAL_SECURITIES_PATTERN = re.compile(r"^Total Securities \$([\d,.()-]+)")
CASH_BALANCE_PATTERN = re.compile(r"^Brokerage Cash Balance \$([\d,.()-]+)")
PORTFOLIO_TOTAL_PATTERN = re.compile(
    r"^Total Priced Portfolio \$([\d,.()-]+)"
)
PAGE_PATTERN = re.compile(r"^Page \d+ of \d+$")


class StatementParseError(ValueError):
    """Raised when statement text does not match the supported layout."""


@dataclass(frozen=True)
class RobinhoodPosition:
    name: str
    symbol: str
    account_type: Literal["Cash", "Margin"]
    quantity: Decimal
    price: Decimal
    market_value: Decimal
    estimated_annual_dividend: Decimal
    dividend_yield: Decimal
    portfolio_percent: Decimal


@dataclass(frozen=True)
class ParsedRobinhoodStatement:
    as_of_date: str
    positions: tuple[RobinhoodPosition, ...]
    securities_total: Decimal
    cash_balance: Decimal
    portfolio_total: Decimal


def parse_decimal(value: str) -> Decimal:
    """Parse US-formatted statement numbers, including parenthesized negatives."""
    is_negative = value.startswith("(") and value.endswith(")")
    normalized = value.replace(",", "").replace("$", "").strip("()")
    try:
        parsed = Decimal(normalized)
    except InvalidOperation as error:
        raise StatementParseError(
            f"Could not parse numeric statement value: {value}"
        ) from error
    return -parsed if is_negative else parsed


def to_iso_date(value: str) -> str:
    try:
        return datetime.strptime(value, "%m/%d/%Y").date().isoformat()
    except ValueError as error:
        raise StatementParseError(f"Could not parse statement date: {value}") from error


def assert_close(
    actual: Decimal,
    expected: Decimal,
    label: str,
    tolerance: Decimal = MONEY_TOLERANCE,
) -> None:
    if abs(actual - expected) > tolerance:
        raise StatementParseError(
            f"{label} did not reconcile: parsed {actual:.2f}, "
            f"statement {expected:.2f}"
        )


def parse_robinhood_statement_text(
    statement_text: str,
) -> ParsedRobinhoodStatement:
    """Parse the English/US Robinhood monthly-statement holdings layout."""
    lines = [line.strip() for line in statement_text.splitlines()]
    period_match = next(
        (
            match
            for line in lines
            if line
            if (match := STATEMENT_PERIOD_PATTERN.fullmatch(line)) is not None
        ),
        None,
    )
    if period_match is None:
        raise StatementParseError("Could not find the Robinhood statement period.")

    as_of_date = to_iso_date(period_match.group("end"))
    positions: list[RobinhoodPosition] = []
    unmatched_holding_lines: list[str] = []
    pending_description: list[str] = []
    is_in_holdings_section = False
    securities_total: Decimal | None = None
    cash_balance: Decimal | None = None
    portfolio_total: Decimal | None = None

    for line in lines:
        if line.startswith(HOLDINGS_HEADER_PREFIX):
            is_in_holdings_section = True
            pending_description = []
            continue

        if is_in_holdings_section and line.startswith("Total Securities "):
            total_match = TOTAL_SECURITIES_PATTERN.match(line)
            if total_match is None:
                raise StatementParseError("Could not parse Total Securities.")
            securities_total = parse_decimal(total_match.group(1))
            is_in_holdings_section = False
            pending_description = []
            continue

        cash_match = CASH_BALANCE_PATTERN.match(line)
        if cash_match:
            cash_balance = parse_decimal(cash_match.group(1))
            continue

        portfolio_match = PORTFOLIO_TOTAL_PATTERN.match(line)
        if portfolio_match:
            portfolio_total = parse_decimal(portfolio_match.group(1))
            continue

        if not is_in_holdings_section or not line:
            continue

        if PAGE_PATTERN.fullmatch(line) or line == "Portfolio Summary":
            pending_description = []
            continue

        holding_match = HOLDING_PATTERN.fullmatch(line)
        if holding_match is None:
            if line.startswith("Estimated Yield:"):
                unmatched_holding_lines.append(line)
            else:
                pending_description.append(line)
            continue

        description = " ".join(pending_description).strip()
        if not description:
            raise StatementParseError(
                "Could not find a description for holding "
                f"{holding_match.group('symbol')}."
            )

        account_type = holding_match.group("account_type")
        if account_type not in {"Cash", "Margin"}:
            raise StatementParseError(f"Unsupported account type: {account_type}")

        position = RobinhoodPosition(
            name=description,
            symbol=holding_match.group("symbol"),
            account_type=account_type,
            quantity=parse_decimal(holding_match.group("quantity")),
            price=parse_decimal(holding_match.group("price")),
            market_value=parse_decimal(holding_match.group("market_value")),
            estimated_annual_dividend=parse_decimal(
                holding_match.group("estimated_annual_dividend")
            ),
            dividend_yield=(
                parse_decimal(holding_match.group("dividend_yield")) / 100
            ),
            portfolio_percent=(
                parse_decimal(holding_match.group("portfolio_percent")) / 100
            ),
        )
        assert_close(
            position.quantity * position.price,
            position.market_value,
            f"{position.symbol} market value",
        )
        positions.append(position)
        pending_description = []

    if unmatched_holding_lines:
        raise StatementParseError(
            f"{len(unmatched_holding_lines)} holding row(s) did not match the "
            "supported Robinhood format."
        )
    if not positions:
        raise StatementParseError(
            "No holdings were found in the Robinhood statement text."
        )
    if securities_total is None or cash_balance is None or portfolio_total is None:
        raise StatementParseError("Could not find all Robinhood portfolio totals.")

    parsed_securities_total = sum(
        (position.market_value for position in positions), Decimal(0)
    )
    assert_close(parsed_securities_total, securities_total, "Total Securities")
    assert_close(
        securities_total + cash_balance,
        portfolio_total,
        "Total Priced Portfolio",
    )

    return ParsedRobinhoodStatement(
        as_of_date=as_of_date,
        positions=tuple(positions),
        securities_total=securities_total,
        cash_balance=cash_balance,
        portfolio_total=portfolio_total,
    )


CSV_HEADERS = (
    "Ticker",
    "Description",
    "Shares",
    "Price",
    "Market Value",
    "Cost Basis",
    "Currency",
    "Account Type",
    "Asset Type",
    "Estimated Annual Dividend",
    "Dividend Yield",
    "Portfolio Percent",
    "Statement Date",
)


def format_decimal(value: Decimal) -> str:
    return format(value, "f")


def robinhood_statement_to_csv(
    statement: ParsedRobinhoodStatement, *, include_cash: bool = True
) -> str:
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(CSV_HEADERS)

    for position in statement.positions:
        writer.writerow(
            (
                position.symbol,
                position.name,
                format_decimal(position.quantity),
                format_decimal(position.price),
                format_decimal(position.market_value),
                "",
                "USD",
                position.account_type,
                "Security",
                format_decimal(position.estimated_annual_dividend),
                format_decimal(position.dividend_yield),
                format_decimal(position.portfolio_percent),
                statement.as_of_date,
            )
        )

    if include_cash:
        writer.writerow(
            (
                "CASH-USD",
                "Brokerage Cash Balance",
                format_decimal(statement.cash_balance),
                "1",
                format_decimal(statement.cash_balance),
                "",
                "USD",
                "Cash",
                "Cash",
                "0",
                "0",
                format_decimal(statement.cash_balance / statement.portfolio_total),
                statement.as_of_date,
            )
        )

    return output.getvalue()


def default_output_path(input_path: str, as_of_date: str) -> Path:
    filename = f"robinhood-holdings-{as_of_date}.csv"
    if input_path != "-":
        return Path(input_path).resolve().parent / filename
    return Path.cwd() / filename


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Convert copied Robinhood monthly-statement text into an "
            "Actual Budget-compatible holdings CSV."
        )
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help="Text file to parse, or - to read copied text from standard input.",
    )
    parser.add_argument(
        "-o",
        "--output",
        help="CSV output path. Use - to write CSV to standard output.",
    )
    parser.add_argument(
        "--exclude-cash",
        action="store_true",
        help="Do not add the synthetic CASH-USD position.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_argument_parser().parse_args(argv)
    if arguments.input == "-":
        statement_text = sys.stdin.read()
    else:
        statement_text = Path(arguments.input).read_text(encoding="utf-8-sig")

    statement = parse_robinhood_statement_text(statement_text)
    csv_text = robinhood_statement_to_csv(
        statement, include_cash=not arguments.exclude_cash
    )
    output_path = arguments.output or str(
        default_output_path(arguments.input, statement.as_of_date)
    )

    if output_path == "-":
        sys.stdout.write(csv_text)
    else:
        resolved_output_path = Path(output_path)
        resolved_output_path.parent.mkdir(parents=True, exist_ok=True)
        resolved_output_path.write_text(csv_text, encoding="utf-8", newline="")
        print(f"Created {resolved_output_path}", file=sys.stderr)

    print(f"Statement date: {statement.as_of_date}", file=sys.stderr)
    print(f"Securities: {len(statement.positions)}", file=sys.stderr)
    if not arguments.exclude_cash:
        print("Included brokerage cash as CASH-USD", file=sys.stderr)
    print(
        "All position values and statement totals reconciled.", file=sys.stderr
    )
    return 0


def cli() -> int:
    """Console entry point with concise, user-facing errors."""
    try:
        return main()
    except (OSError, StatementParseError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
