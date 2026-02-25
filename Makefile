.PHONY: setup chrome scrape analyze verify send clean help

VENV   = .venv
PYTHON = $(VENV)/bin/python
PIP    = $(VENV)/bin/pip

.DEFAULT_GOAL := help

help: ## Show available commands
	@echo "DoorDash Receipt Scraper & Insurance Claim Tool"
	@echo ""
	@echo "Quick start:"
	@echo "  make setup   # one-time install"
	@echo "  make chrome  # open Chrome with debugging"
	@echo "  make scrape  # download all receipts"
	@echo "  make send    # email receipts to insurance"
	@echo ""
	@grep -E '^[a-z_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  %-12s %s\n", $$1, $$2}'

setup: ## Install dependencies and browser
	python3 -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt
	$(VENV)/bin/playwright install chromium
	@echo ""
	@echo "Setup complete. Next: make chrome"

chrome: ## Start Chrome with remote debugging
	@open -na "/Applications/Google Chrome.app" --args \
		--remote-debugging-port=9222 \
		--user-data-dir="$$(pwd)/.chrome_profile" \
		--no-first-run --no-default-browser-check
	@echo "Chrome started. Log in to DoorDash at https://www.doordash.com/orders"

scrape: ## Download receipts (use ORDERS=N to limit)
	$(PYTHON) doordash_receipts.py scrape $(if $(ORDERS),-n $(ORDERS))

analyze: ## Show spending totals from downloaded receipts
	$(PYTHON) doordash_receipts.py analyze

verify: ## Check receipt date coverage for gaps
	$(PYTHON) doordash_receipts.py verify

send: ## Email receipts to insurance (prompted for password)
	$(PYTHON) doordash_receipts.py send

clean: ## Remove generated files
	rm -rf receipts/ .chrome_profile/ __pycache__/ *.log
	@echo "Cleaned."
