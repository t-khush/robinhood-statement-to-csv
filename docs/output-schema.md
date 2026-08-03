# Output schema

The converter writes one row per security and, by default, one synthetic cash
row. Numeric fields are emitted as plain decimal values without currency signs
or thousands separators.

| Column | Meaning |
| --- | --- |
| `Ticker` | Robinhood symbol or `CASH-USD` for the synthetic cash row |
| `Description` | Security name from the statement |
| `Shares` | Quantity held; brokerage cash uses its dollar balance |
| `Price` | Statement price per share; brokerage cash uses `1` |
| `Market Value` | Position value as of the statement date |
| `Cost Basis` | Blank because the portfolio summary does not provide it |
| `Currency` | `USD` for the supported statement format |
| `Account Type` | Robinhood's displayed account type, or `Cash` |
| `Asset Type` | `Security` or `Cash` |
| `Estimated Annual Dividend` | Statement-provided annual dividend estimate |
| `Dividend Yield` | Decimal rate, such as `0.0125` for 1.25% |
| `Portfolio Percent` | Decimal share of the total priced portfolio |
| `Statement Date` | Statement end date in `YYYY-MM-DD` format |

Actual Budget's importer requires `Ticker`, `Shares`, and `Market Value`. The
remaining columns enrich the snapshot or document its source.
