import csv
import unittest
from decimal import Decimal
from io import StringIO

from robinhood_statement_to_csv import (
    StatementParseError,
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
        rows = list(
            csv.DictReader(StringIO(robinhood_statement_to_csv(statement)))
        )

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


if __name__ == "__main__":
    unittest.main()
