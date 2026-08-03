# Changelog

Notable changes are documented here. This project follows
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2026-08-02

### Added

- Direct, local PDF input using `pypdf`.
- Complete all-page text output before holdings parsing.
- Configurable `--text-output` path and image-only PDF detection.

### Changed

- The parser now tolerates PDF-extractor whitespace and page breaks in addition
  to text copied from the entire PDF.
- PDF input is now the primary documented workflow; text files and standard
  input remain supported fallbacks.

## [0.1.0] - 2026-08-02

### Added

- Strict parser for copied English/US Robinhood monthly-statement text.
- Actual Budget-compatible holdings CSV output.
- Optional synthetic `CASH-USD` position.
- Position-level and portfolio-total reconciliation.
- File and standard-input CLI workflows.
- Sanitized fixtures, automated tests, and GitHub Actions CI.
