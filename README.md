# DoorDash Receipt Scraper

Download, organize, and submit DoorDash receipts for insurance claims.

Built out of necessity after a kitchen flood left me needing months of food delivery receipts for an insurance claim. This tool automates the entire process — scraping receipts, organizing them by date, analyzing spending, and emailing everything directly to your insurance company.

## What it does

- **Scrapes** every receipt from your DoorDash order history as a PDF
- **Names files by date** (`07-15-2025-a.pdf`, `07-15-2025-b.pdf` for multiple orders per day)
- **Analyzes spending** with monthly breakdowns and daily averages
- **Verifies completeness** by checking for date gaps
- **Emails receipts** directly to your insurance claims address in compliant batches

## Quick start

```bash
make setup          # install dependencies (one time)
make chrome         # open Chrome with debugging
# → log in to DoorDash at https://www.doordash.com/orders
make scrape         # download all receipts
make analyze        # see spending totals
make send           # email to insurance
```

## Requirements

- Python 3.8+
- Google Chrome
- DoorDash account

## Setup

```bash
git clone https://github.com/yourusername/doordash-receipt-scraper.git
cd doordash-receipt-scraper
make setup
```

This creates a virtual environment, installs dependencies, and downloads the Chromium browser for automation.

## Usage

### 1. Start Chrome

```bash
make chrome
```

This opens Chrome with remote debugging enabled. Navigate to [doordash.com/orders](https://www.doordash.com/orders) and log in.

### 2. Scrape receipts

```bash
make scrape              # download all available receipts
make scrape ORDERS=50    # limit to 50 most recent orders
```

Receipts are saved to `receipts/` with date-based filenames:

```
receipts/
├── 06-15-2025-a.pdf
├── 06-15-2025-b.pdf
├── 07-20-2025-a.pdf
├── 08-31-2025-a.pdf
└── ...
```

### 3. Analyze spending

```bash
make analyze
```

```
Analyzed 250/250 receipts in receipts
Total spending: $8,722.09
Average per order: $34.89

Monthly breakdown:
  July 2025: $2,737.50  (89 orders)
  August 2025: $5,063.12  (127 orders)
  September 2025: $753.91  (27 orders)
```

### 4. Verify completeness

```bash
make verify
```

```
Date range: 2025-06-09 to 2025-09-09 (93 days)
Days with receipts: 73/93 (78.5%)
Total receipts: 250

Missing days (20):
  06/10/2025 (Tuesday)
  ...

Coverage: GOOD
```

### 5. Email to insurance

```bash
make send
```

You'll be prompted for:
- Gmail address
- Gmail app password ([create one here](https://myaccount.google.com/apppasswords))
- Claims email address

The tool batches receipts to comply with common email limits (10 attachments per email, 7 MB per file, 30 MB total).

### Advanced CLI

```bash
python doordash_receipts.py scrape -n 100 -o july_receipts
python doordash_receipts.py analyze -o july_receipts
python doordash_receipts.py verify -o july_receipts
python doordash_receipts.py send -o july_receipts \
    --gmail-user you@gmail.com \
    --to-email claims@insurance.com \
    --password YOUR_APP_PASSWORD \
    --subject-prefix "Kitchen Flood Claim - July Receipts"
```

## How it works

The scraper connects to a running Chrome instance via the [Chrome DevTools Protocol](https://chromedevtools.github.io/devtools-protocol/). This approach bypasses Cloudflare bot detection because it uses your real browser session — you log in manually, then the script navigates programmatically.

For each order, the tool:
1. Opens the order detail page
2. Waits for content to load
3. Extracts the order date from the page text
4. Generates a PDF with print-quality formatting
5. Saves it with a date-based filename

The analyzer uses [pdfplumber](https://github.com/jsvine/pdfplumber) to extract dollar amounts from the saved PDFs.

## Insurance claim tips

- **Start the data request early.** DoorDash's CSV export doesn't include full receipt details. This tool captures the complete receipt.
- **Submit monthly.** Don't wait until the end — submit each month's receipts as you go.
- **Verify coverage.** Use `make verify` to check for date gaps before submitting.
- **Keep originals.** The `receipts/` folder is your source of truth. Back it up.
- **Check your policy.** Coverage D (Loss of Use / Additional Living Expenses) typically covers food delivery when your kitchen is unusable. This coverage usually has no deductible.

## Troubleshooting

**Chrome won't connect**
- Make sure no other Chrome instances are running: `pkill -f Chrome`
- Restart with `make chrome`

**No order links found**
- You're probably on an individual order page, not the listing page
- Navigate to `https://www.doordash.com/orders` (not `/consumer/orders`)

**Missing recent orders**
- The scraper skips files that already exist — run it again to pick up new orders
- Scroll down on the orders page before scraping to load older orders

**PDFs are blank or tiny**
- Some orders may not have loaded fully — re-run and existing files are skipped

## Contributing

Issues and PRs welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
