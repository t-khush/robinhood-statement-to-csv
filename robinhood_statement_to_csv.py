#!/usr/bin/env python3
"""Extract a Robinhood monthly-statement PDF and convert it to holdings CSV.

PDF text extraction, validation, and CSV generation all run locally. The
utility does not contact Robinhood or send statement contents over the network.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from io import StringIO
from pathlib import Path
from typing import Literal

VERSION = "0.2.1"
MONEY_TOLERANCE = Decimal("0.011")
STATEMENT_PERIOD_PATTERN = re.compile(
    r"\b(?P<start>\d{2}/\d{2}/\d{4})\s+to\s+"
    r"(?P<end>\d{2}/\d{2}/\d{4})\b"
)
HOLDING_PATTERN = re.compile(
    r"Estimated Yield:\s*(?P<dividend_yield>[\d.]+)%\s+"
    r"(?P<symbol>\S+)\s+"
    r"(?P<account_type>Cash|Margin)\s+"
    r"(?P<quantity>[\d,.()-]+)\s+"
    r"\$(?P<price>[\d,.()-]+)\s+"
    r"\$(?P<market_value>[\d,.()-]+)\s+"
    r"\$(?P<estimated_annual_dividend>[\d,.()-]+)\s+"
    r"(?P<portfolio_percent>[\d.]+)%"
)
TOTAL_SECURITIES_PATTERN = re.compile(r"Total Securities\s+\$(?P<value>[\d,.()-]+)")
CASH_BALANCE_PATTERN = re.compile(r"Brokerage Cash Balance\s+\$(?P<value>[\d,.()-]+)")
PORTFOLIO_TOTAL_PATTERN = re.compile(
    r"Total Priced Portfolio\s+\$(?P<value>[\d,.()-]+)"
)
HOLDINGS_HEADER_PATTERN = re.compile(
    r"Securities Held in Account\s+Sym\s*/\s*Cusip\s+Acct Type\s+Qty\s+"
    r"Price\s+Mkt Value\s+Est\. Dividend Yield\s+% of Total Portfolio",
    re.IGNORECASE,
)
PAGE_DECORATION_PATTERN = re.compile(r"Page\s+\d+\s+of\s+\d+", re.IGNORECASE)
PORTFOLIO_SUMMARY_PATTERN = re.compile(r"Portfolio Summary", re.IGNORECASE)


class StatementParseError(ValueError):
    """Raised when statement text does not match the supported layout."""


class PdfExtractionError(ValueError):
    """Raised when readable text cannot be extracted from a PDF."""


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
        month, day, year = (int(part) for part in value.split("/"))
        return date(year, month, day).isoformat()
    except (TypeError, ValueError) as error:
        raise StatementParseError(f"Could not parse statement date: {value}") from error


def assert_close(
    actual: Decimal,
    expected: Decimal,
    label: str,
    tolerance: Decimal = MONEY_TOLERANCE,
) -> None:
    if abs(actual - expected) > tolerance:
        raise StatementParseError(
            f"{label} did not reconcile: parsed {actual:.2f}, statement {expected:.2f}"
        )


def parse_robinhood_statement_text(
    statement_text: str,
) -> ParsedRobinhoodStatement:
    """Parse copied or PDF-extracted English/US Robinhood statement text."""
    normalized = re.sub(
        r"\s+",
        " ",
        statement_text.replace("\u00a0", " ").replace("\u2212", "-"),
    ).strip()
    if not normalized:
        raise StatementParseError(
            "The PDF or text input did not contain readable text."
        )

    period_match = STATEMENT_PERIOD_PATTERN.search(normalized)
    if period_match is None:
        raise StatementParseError("Could not find the Robinhood statement period.")

    as_of_date = to_iso_date(period_match.group("end"))
    section_start = normalized.find("Securities Held in Account")
    if section_start < 0:
        raise StatementParseError("Could not find the Robinhood portfolio summary.")

    after_section_start = normalized[section_start:]
    securities_total_match = TOTAL_SECURITIES_PATTERN.search(after_section_start)
    if securities_total_match is None:
        raise StatementParseError(
            "Could not find Total Securities in the Robinhood portfolio summary."
        )

    holdings_section = after_section_start[: securities_total_match.start()]
    positions: list[RobinhoodPosition] = []
    description_start = 0

    for holding_match in HOLDING_PATTERN.finditer(holdings_section):
        description = holdings_section[description_start : holding_match.start()]
        description = HOLDINGS_HEADER_PATTERN.sub(" ", description)
        description = PAGE_DECORATION_PATTERN.sub(" ", description)
        description = PORTFOLIO_SUMMARY_PATTERN.sub(" ", description)
        description = re.sub(r"\s+", " ", description).strip()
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
            dividend_yield=(parse_decimal(holding_match.group("dividend_yield")) / 100),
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
        description_start = holding_match.end()

    estimated_yield_count = holdings_section.count("Estimated Yield:")
    if not positions:
        raise StatementParseError(
            "No holdings were found in the Robinhood portfolio summary."
        )
    if estimated_yield_count != len(positions):
        raise StatementParseError(
            f"{estimated_yield_count - len(positions)} holding row(s) did not match the "
            "supported Robinhood format."
        )

    totals_text = after_section_start[securities_total_match.start() :]
    cash_match = CASH_BALANCE_PATTERN.search(totals_text)
    portfolio_match = PORTFOLIO_TOTAL_PATTERN.search(totals_text)
    if cash_match is None or portfolio_match is None:
        raise StatementParseError("Could not find all Robinhood portfolio totals.")

    securities_total = parse_decimal(securities_total_match.group("value"))
    cash_balance = parse_decimal(cash_match.group("value"))
    portfolio_total = parse_decimal(portfolio_match.group("value"))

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


def is_pdf_path(input_path: Path) -> bool:
    """Detect PDF input by extension or file signature."""
    if input_path.suffix.lower() == ".pdf":
        return True
    try:
        with input_path.open("rb") as stream:
            return stream.read(5) == b"%PDF-"
    except OSError:
        return False


def extract_pdf_text(input_path: Path) -> tuple[str, int]:
    """Extract text from every PDF page in reading order, entirely locally."""
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise PdfExtractionError(
            "PDF input requires pypdf. Install this project with "
            "'python3 -m pip install .' and try again."
        ) from error

    try:
        reader = PdfReader(input_path)
        if reader.is_encrypted and reader.decrypt("") == 0:
            raise PdfExtractionError(
                "The PDF is password-protected. Save an unlocked copy and try again."
            )

        pages: list[str] = []
        for page in reader.pages:
            if "/Contents" not in page:
                page_text = ""
            else:
                # Robinhood's selectable text and Cmd+C output follow the PDF
                # content stream. Layout mode visually sorts columns and can
                # move the ticker/quantity before the row's Estimated Yield,
                # making otherwise valid portfolio-summary rows unparseable.
                page_text = page.extract_text()
            pages.append((page_text or "").rstrip())
    except PdfExtractionError:
        raise
    except Exception as error:
        raise PdfExtractionError(
            f"Could not extract text from PDF {input_path}: {error}"
        ) from error

    extracted_text = "\n\f\n".join(pages).strip()
    if len(re.sub(r"\s+", "", extracted_text)) < 20:
        raise PdfExtractionError(
            "The PDF did not contain enough selectable text. It may be an "
            "image-only scan that needs local OCR first."
        )
    return extracted_text + "\n", len(pages)


def default_output_path(input_path: str, as_of_date: str) -> Path:
    filename = f"robinhood-holdings-{as_of_date}.csv"
    if input_path != "-":
        return Path(input_path).resolve().parent / filename
    return Path.cwd() / filename


def default_text_output_path(input_path: Path) -> Path:
    return input_path.with_name(f"{input_path.stem}-extracted.txt")


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Extract a Robinhood monthly-statement PDF and convert its "
            "portfolio summary into an Actual Budget-compatible holdings CSV."
        )
    )
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument(
        "input",
        nargs="?",
        default="-",
        help=(
            "PDF or previously extracted text file to parse. Use - to read "
            "copied text from standard input."
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        help="CSV output path. Use - to write CSV to standard output.",
    )
    parser.add_argument(
        "--text-output",
        help=(
            "Path for complete PDF-extracted text. Defaults to "
            "<pdf-name>-extracted.txt. Use - to write it to standard output."
        ),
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
        if arguments.text_output:
            raise StatementParseError(
                "--text-output can only be used when the input is a PDF."
            )
        statement_text = sys.stdin.read()
    else:
        input_path = Path(arguments.input)
        if is_pdf_path(input_path):
            statement_text, page_count = extract_pdf_text(input_path)
            text_output = arguments.text_output or str(
                default_text_output_path(input_path)
            )
            if text_output == "-":
                if arguments.output == "-":
                    raise StatementParseError(
                        "--text-output - and --output - cannot both use standard output."
                    )
                sys.stdout.write(statement_text)
            else:
                text_output_path = Path(text_output)
                if text_output_path.resolve() == input_path.resolve():
                    raise StatementParseError(
                        "The extracted text path cannot overwrite the input PDF."
                    )
                text_output_path.parent.mkdir(parents=True, exist_ok=True)
                text_output_path.write_text(
                    statement_text, encoding="utf-8", newline=""
                )
                print(
                    f"Extracted {page_count} PDF page(s) to {text_output_path}",
                    file=sys.stderr,
                )
        else:
            if arguments.text_output:
                raise StatementParseError(
                    "--text-output can only be used when the input is a PDF."
                )
            statement_text = input_path.read_text(encoding="utf-8-sig")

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
    print("All position values and statement totals reconciled.", file=sys.stderr)
    return 0


def cli() -> int:
    """Console entry point with concise, user-facing errors."""
    try:
        return main()
    except (OSError, PdfExtractionError, StatementParseError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(cli())
