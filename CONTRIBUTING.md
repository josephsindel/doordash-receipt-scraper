# Contributing

Issues and PRs are welcome.

## Setup

```bash
make setup
pip install black flake8 isort mypy   # dev tools
```

## Code style

- Format with `black --line-length 88`
- Sort imports with `isort --profile black`
- Lint with `flake8 --max-line-length 88`
- Type-check with `mypy --ignore-missing-imports`

## Testing

Test against your own DoorDash account. The scraper requires a live Chrome session, so there are no automated integration tests — manual verification is expected.

## Ideas for contribution

- Support for other delivery platforms (Uber Eats, Grubhub, Instacart)
- CSV export alongside PDFs
- Receipt categorization (groceries vs restaurants)
- Date range filtering during scrape
- Windows and Linux Chrome path detection
- Automated tests with mock pages
