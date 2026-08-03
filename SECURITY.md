# Security policy

## Supported versions

Security fixes are applied to the latest release on the `main` branch.

## Reporting a vulnerability

Use GitHub's private vulnerability-reporting feature from the repository's
**Security** tab when it is available. Do not open a public issue containing a
real statement, account number, identity information, or portfolio data.

If a minimal example is necessary, replace all sensitive information with
synthetic values before sharing it. Maintainers should acknowledge a private
report within seven days and coordinate disclosure after a fix is available.

## Data handling

The utility is designed to run locally without network access. It reads a PDF
or copied statement text, writes the full extracted text beside PDF input, and
writes a CSV at the path selected by the user. It does not transmit telemetry,
access Robinhood credentials, or send statement contents to another service.
