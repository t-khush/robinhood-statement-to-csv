import csv
import tempfile
import unittest
from decimal import Decimal
from io import StringIO
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from robinhood_statement_to_csv import (
    PdfExtractionError,
    StatementParseError,
    extract_pdf_text,
    main,
    parse_robinhood_statement_text,
    robinhood_statement_to_csv,
)

SANITIZED_STATEMENT = """01/01/2026 to 01/31/2026
Page 2 of 3
Portfolio Summary
Securities Held in Account Sym/Cusip Acct Type Qty Price Mkt Value Est. Dividend Yield % of Total Portfolio
Example Corporation
Estimated Yield: 0.50% EXMP Margin 10.5 $20.00000 $210.00 $1.05 84.00%
Page 3 of 3
Portfolio Summary
Securities Held in Account Sym/Cusip Acct Type Qty Price Mkt Value Est. Dividend Yield % of Total Portfolio
Sample Multi-Line
Fund Name
Estimated Yield: 2.00% SAMP Cash 2 $10.00000 $20.00 $0.40 8.00%
Total Securities $230.00 $1.45 92.00%
Brokerage Cash Balance $20.00 8.00%
Total Priced Portfolio $250.00
"""


def _escape_pdf_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _add_text_page(writer: PdfWriter, lines: list[str]) -> None:
    page = writer.add_blank_page(width=1600, height=1000)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_reference = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_reference})}
    )
    commands = ["BT", "/F1 10 Tf", "36 950 Td", "16 TL"]
    for line in lines:
        commands.extend((f"({_escape_pdf_text(line)}) Tj", "T*"))
    commands.append("ET")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(commands).encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)


def create_sanitized_pdf(path: Path) -> None:
    lines = SANITIZED_STATEMENT.strip().splitlines()
    writer = PdfWriter()
    _add_text_page(writer, lines[:4])
    _add_text_page(writer, lines[4:])
    with path.open("wb") as stream:
        writer.write(stream)


class RobinhoodStatementParserTest(unittest.TestCase):
    def test_parses_positions_and_reconciles_totals(self) -> None:
        statement = parse_robinhood_statement_text(SANITIZED_STATEMENT)

        self.assertEqual(statement.as_of_date, "2026-01-31")
        self.assertEqual(len(statement.positions), 2)
        self.assertEqual(statement.positions[1].name, "Sample Multi-Line Fund Name")
        self.assertEqual(statement.securities_total, Decimal("230.00"))
        self.assertEqual(statement.cash_balance, Decimal("20.00"))
        self.assertEqual(statement.portfolio_total, Decimal("250.00"))

    def test_generates_actual_compatible_csv_with_cash(self) -> None:
        statement = parse_robinhood_statement_text(SANITIZED_STATEMENT)
        rows = list(csv.DictReader(StringIO(robinhood_statement_to_csv(statement))))

        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["Ticker"], "EXMP")
        self.assertEqual(rows[0]["Cost Basis"], "")
        self.assertEqual(rows[-1]["Ticker"], "CASH-USD")
        self.assertEqual(rows[-1]["Market Value"], "20.00")

    def test_rejects_a_total_that_does_not_reconcile(self) -> None:
        invalid_statement = SANITIZED_STATEMENT.replace(
            "Total Securities $230.00", "Total Securities $231.00"
        )

        with self.assertRaisesRegex(StatementParseError, "did not reconcile"):
            parse_robinhood_statement_text(invalid_statement)

    def test_extracts_every_pdf_page_and_parses_the_result(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "statement.pdf"
            create_sanitized_pdf(pdf_path)

            extracted_text, page_count = extract_pdf_text(pdf_path)
            statement = parse_robinhood_statement_text(extracted_text)

            self.assertEqual(page_count, 2)
            self.assertIn("01/01/2026 to 01/31/2026", extracted_text)
            self.assertIn("Total Priced Portfolio $250.00", extracted_text)
            self.assertEqual(statement.as_of_date, "2026-01-31")
            self.assertEqual(len(statement.positions), 2)

    def test_pdf_cli_writes_extracted_text_before_generating_csv(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "statement.pdf"
            create_sanitized_pdf(pdf_path)

            result = main([str(pdf_path)])

            text_path = Path(directory) / "statement-extracted.txt"
            csv_path = Path(directory) / "robinhood-holdings-2026-01-31.csv"
            self.assertEqual(result, 0)
            self.assertTrue(text_path.exists())
            self.assertIn("Example Corporation", text_path.read_text())
            self.assertTrue(csv_path.exists())
            self.assertIn("CASH-USD", csv_path.read_text())

    def test_keeps_extracted_text_when_pdf_parsing_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "changed-layout.pdf"
            invalid_text = SANITIZED_STATEMENT.replace(
                "Total Securities $230.00", "Total Securities $231.00"
            )
            lines = invalid_text.strip().splitlines()
            writer = PdfWriter()
            _add_text_page(writer, lines)
            with pdf_path.open("wb") as stream:
                writer.write(stream)

            with self.assertRaisesRegex(StatementParseError, "did not reconcile"):
                main([str(pdf_path)])

            text_path = Path(directory) / "changed-layout-extracted.txt"
            self.assertTrue(text_path.exists())
            self.assertIn("Total Securities $231.00", text_path.read_text())
            self.assertFalse(
                (Path(directory) / "robinhood-holdings-2026-01-31.csv").exists()
            )

    def test_rejects_an_image_only_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            pdf_path = Path(directory) / "scan.pdf"
            writer = PdfWriter()
            writer.add_blank_page(width=612, height=792)
            with pdf_path.open("wb") as stream:
                writer.write(stream)

            with self.assertRaisesRegex(PdfExtractionError, "local OCR"):
                extract_pdf_text(pdf_path)


if __name__ == "__main__":
    unittest.main()
