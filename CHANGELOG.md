# Changelog

## 2.0.0 — 2026-02-25

Complete rewrite as a single unified CLI tool.

- **Single entry point** — `doordash_receipts.py` with `scrape`, `analyze`, `verify`, and `send` subcommands
- **Resilient scraping** — reconnects to Chrome between each receipt to handle session drops
- **Insurance email workflow** — batch and send receipts directly to a claims address via Gmail SMTP
- **Date coverage verification** — check for gaps before submitting
- **Clean project structure** — one script, one Makefile, clear documentation

## 1.0.0 — 2025-09-09

Initial release.

- Automated receipt downloading with Chrome DevTools Protocol
- Date-based filename generation (MM-DD-YYYY-a.pdf)
- PDF expense analysis with dollar amount extraction
- Cloudflare bypass using real Chrome sessions
