#!/usr/bin/env python3
"""
DoorDash Receipt Scraper & Insurance Claim Tool

A turnkey solution for downloading, organizing, analyzing, and submitting
DoorDash receipts for insurance claims, expense tracking, and tax documentation.

Usage:
    python doordash_receipts.py scrape              # Download all receipts
    python doordash_receipts.py analyze              # Analyze spending totals
    python doordash_receipts.py verify               # Verify capture completeness
    python doordash_receipts.py send --password XXX  # Email receipts to insurance

Author: Joseph Sindel
License: MIT
"""

import argparse
import asyncio
import getpass
import logging
import re
import smtplib
import sys
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from playwright.async_api import Page, async_playwright

__version__ = "2.0.0"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.StreamHandler()],
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

DATE_PATTERNS: List[Tuple[str, str]] = [
    (r"([A-Z][a-z]+,\s+[A-Z][a-z]+\s+\d{1,2},\s+\d{4})", "%A, %B %d, %Y"),
    (r"([A-Z][a-z]+\s+\d{1,2},\s+\d{4})", "%B %d, %Y"),
    (r"([A-Z][a-z]{2}\s+\d{1,2},\s+\d{4})", "%b %d, %Y"),
    (r"(\d{1,2}/\d{1,2}/\d{4})", "%m/%d/%Y"),
    (r"(\d{4}-\d{2}-\d{2})", "%Y-%m-%d"),
]


def parse_date_from_text(text: str) -> Optional[date]:
    """Extract the most recent plausible date from page text."""
    found: List[date] = []
    for regex, fmt in DATE_PATTERNS:
        for match in re.findall(regex, text):
            try:
                d = datetime.strptime(re.sub(r"\s+", " ", match.strip()), fmt).date()
                if 2020 <= d.year <= 2030:
                    found.append(d)
            except ValueError:
                continue
    return max(found) if found else None


def date_filename(order_date: Optional[date], counters: Dict[str, int]) -> str:
    """Generate ``MM-DD-YYYY-a.pdf`` style filename."""
    if not order_date:
        ts = datetime.now().strftime("%m-%d-%Y-%H%M%S")
        return f"no-date-{ts}.pdf"
    key = order_date.strftime("%m-%d-%Y")
    idx = counters[key]
    letter = chr(ord("a") + idx) if idx < 26 else str(idx + 1)
    counters[key] += 1
    return f"{key}-{letter}.pdf"


# ---------------------------------------------------------------------------
# Scraper
# ---------------------------------------------------------------------------

ORDERS_URL = "https://www.doordash.com/orders"
CDP_ENDPOINT = "http://127.0.0.1:9222"

LINK_SCRIPT = """
() => {
    const s = new Set();
    document.querySelectorAll('a[href]').forEach(a => {
        const h = a.getAttribute('href');
        if (h && h.includes('/orders/')) {
            const u = h.startsWith('/') ? 'https://www.doordash.com' + h : h;
            const c = u.split('?')[0].split('#')[0];
            if (c.match(/\\/orders\\/[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/))
                s.add(c);
        }
    });
    return Array.from(s);
}
"""


async def _connect(playwright):
    """Connect to a running Chrome with CDP."""
    browser = await playwright.chromium.connect_over_cdp(CDP_ENDPOINT)
    if not browser.contexts:
        raise RuntimeError("No browser contexts. Is Chrome open?")
    ctx = browser.contexts[0]
    page = ctx.pages[-1] if ctx.pages else await ctx.new_page()
    return browser, ctx, page


async def _ensure_orders_page(page: Page) -> None:
    """Navigate to the orders listing page if not already there."""
    url = page.url
    if "/orders/" in url or "consumer" in url or "/orders" not in url:
        await page.goto(ORDERS_URL, wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)


async def collect_order_links() -> List[str]:
    """Scroll the orders page and collect all order detail URLs."""
    async with async_playwright() as pw:
        _, _, page = await _connect(pw)
        await _ensure_orders_page(page)

        prev, stable = 0, 0
        for rnd in range(50):
            await page.mouse.wheel(0, 5000)
            await page.wait_for_timeout(2000)
            if rnd % 3 == 0:
                cur = await page.evaluate(
                    "() => document.querySelectorAll('a[href*=\"/orders/\"]').length"
                )
                logger.info("Scroll %d: %d links", rnd, cur)
                if cur == prev:
                    stable += 1
                else:
                    stable = 0
                    prev = cur
                if stable >= 3:
                    break

        raw = await page.evaluate(LINK_SCRIPT)
        links = sorted(set(raw), reverse=True)
        logger.info("Collected %d unique order links", len(links))
        return links


async def capture_receipt(
    url: str, output_dir: Path, counters: Dict[str, int]
) -> Tuple[str, Optional[date], str]:
    """Open one order in Chrome, extract its date, and save a PDF."""
    async with async_playwright() as pw:
        _, _, page = await _connect(pw)
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(4000)

        text = await page.evaluate("() => document.body.innerText || ''")
        order_date = parse_date_from_text(text)
        filename = date_filename(order_date, counters)
        out = output_dir / filename

        if out.exists():
            return filename, order_date, "skipped"

        await page.evaluate("window.scrollTo(0,0)")
        await page.wait_for_timeout(500)
        await page.emulate_media(media="print")
        await page.pdf(
            path=str(out),
            format="Letter",
            print_background=True,
            scale=0.8,
            margin={
                "top": "0.4in",
                "bottom": "0.4in",
                "left": "0.4in",
                "right": "0.4in",
            },
        )
        size = out.stat().st_size
        return filename, order_date, "ok" if size > 3000 else "small"


def cmd_scrape(args: argparse.Namespace) -> None:
    """Download receipts from DoorDash."""
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)

    logger.info("Collecting order links ...")
    links = asyncio.run(collect_order_links())
    if not links:
        logger.error("No order links found. Make sure Chrome is on the orders page.")
        sys.exit(1)

    if args.max_orders and len(links) > args.max_orders:
        links = links[: args.max_orders]
        logger.info("Limited to %d orders", args.max_orders)

    counters: Dict[str, int] = defaultdict(int)
    ok = skip = fail = 0

    for i, url in enumerate(links, 1):
        try:
            name, dt, status = asyncio.run(capture_receipt(url, out, counters))
            ds = dt.strftime("%m/%d/%Y") if dt else "no date"
            if status == "skipped":
                skip += 1
                logger.info("[%d/%d] skip  %s", i, len(links), name)
            else:
                ok += 1
                logger.info("[%d/%d] saved %s (%s)", i, len(links), name, ds)
        except Exception as exc:
            fail += 1
            logger.warning("[%d/%d] error %s", i, len(links), exc)
        time.sleep(2)

    print(f"\nDone  saved={ok}  skipped={skip}  errors={fail}  dir={out}")


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------


def _extract_total(pdf_path: Path) -> Optional[float]:
    """Pull the order total from a receipt PDF."""
    try:
        import pdfplumber
    except ImportError:
        sys.exit("pdfplumber required: pip install pdfplumber")

    try:
        with pdfplumber.open(pdf_path) as pdf:
            text = "".join(p.extract_text() or "" for p in pdf.pages)
    except Exception:
        return None

    patterns = [
        r"Total\s*\$?([\d,]+\.\d{2})",
        r"TOTAL\s*\$?([\d,]+\.\d{2})",
        r"Amount Charged\s*\$?([\d,]+\.\d{2})",
    ]
    for pat in patterns:
        matches = re.findall(pat, text, re.IGNORECASE)
        if matches:
            try:
                return float(matches[-1].replace(",", ""))
            except ValueError:
                continue
    # fallback: largest dollar amount
    amounts = re.findall(r"\$?([\d,]+\.\d{2})", text)
    vals = []
    for a in amounts:
        try:
            vals.append(float(a.replace(",", "")))
        except ValueError:
            continue
    return max(vals) if vals else None


def _parse_filename_date(name: str) -> Optional[date]:
    """Parse MM-DD-YYYY from a receipt filename."""
    try:
        parts = name.split("-")
        return date(int(parts[2]), int(parts[0]), int(parts[1]))
    except (ValueError, IndexError):
        return None


def cmd_analyze(args: argparse.Namespace) -> None:
    """Analyze receipt PDFs and print spending summary."""
    rdir = Path(args.output)
    pdfs = sorted(rdir.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {rdir}")

    monthly: Dict[str, float] = defaultdict(float)
    monthly_count: Dict[str, int] = defaultdict(int)
    total = 0.0
    ok = 0

    for pdf in pdfs:
        amt = _extract_total(pdf)
        if amt is None:
            continue
        ok += 1
        total += amt
        fd = _parse_filename_date(pdf.name)
        if fd:
            key = fd.strftime("%Y-%m")
            monthly[key] += amt
            monthly_count[key] += 1

    print(f"\nAnalyzed {ok}/{len(pdfs)} receipts in {rdir}")
    print(f"Total spending: ${total:,.2f}")
    if ok:
        print(f"Average per order: ${total / ok:.2f}\n")
    print("Monthly breakdown:")
    for m in sorted(monthly):
        label = datetime.strptime(m, "%Y-%m").strftime("%B %Y")
        cnt = monthly_count[m]
        print(f"  {label}: ${monthly[m]:,.2f}  ({cnt} orders)")
    print(f"\nClaim total: ${total:,.2f}")


# ---------------------------------------------------------------------------
# Verify
# ---------------------------------------------------------------------------


def cmd_verify(args: argparse.Namespace) -> None:
    """Check receipt date coverage and flag gaps."""
    rdir = Path(args.output)
    pdfs = sorted(rdir.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {rdir}")

    dates: Dict[date, int] = defaultdict(int)
    for pdf in pdfs:
        fd = _parse_filename_date(pdf.name)
        if fd:
            dates[fd] += 1

    if not dates:
        sys.exit("Could not parse dates from filenames")

    first, last = min(dates), max(dates)
    total_days = (last - first).days + 1
    covered = len(dates)
    missing = []
    cur = first
    while cur <= last:
        if cur not in dates:
            missing.append(cur)
        cur += timedelta(days=1)

    print(f"\nDate range: {first} to {last} ({total_days} days)")
    print(
        f"Days with receipts: {covered}/{total_days} ({covered / total_days * 100:.1f}%)"
    )
    print(f"Total receipts: {sum(dates.values())}")

    if missing:
        print(f"\nMissing days ({len(missing)}):")
        for d in missing[:20]:
            print(f"  {d.strftime('%m/%d/%Y (%A)')}")
        if len(missing) > 20:
            print(f"  ... and {len(missing) - 20} more")
    else:
        print("\nNo missing days!")

    if covered / total_days >= 0.95:
        print("\nCoverage: EXCELLENT")
    elif covered / total_days >= 0.80:
        print("\nCoverage: GOOD")
    else:
        print("\nCoverage: INCOMPLETE - consider re-running scrape")


# ---------------------------------------------------------------------------
# Send
# ---------------------------------------------------------------------------


def cmd_send(args: argparse.Namespace) -> None:
    """Batch and email receipt PDFs to an insurance claims address."""
    rdir = Path(args.output)
    pdfs = sorted(rdir.glob("*.pdf"))
    if not pdfs:
        sys.exit(f"No PDFs found in {rdir}")

    # Filter to only files under 7 MB (USAA limit)
    eligible = [p for p in pdfs if p.stat().st_size <= 7 * 1024 * 1024]
    skipped = len(pdfs) - len(eligible)
    if skipped:
        logger.warning("Skipping %d files over 7 MB attachment limit", skipped)

    # Batch into groups of 10
    batches: List[List[Path]] = []
    for i in range(0, len(eligible), 10):
        batches.append(eligible[i : i + 10])

    gmail_user = args.gmail_user
    to_email = args.to_email
    password = args.password

    if not password:
        print("Get a Gmail app password at: https://myaccount.google.com/apppasswords")
        password = getpass.getpass("Gmail app password: ").replace(" ", "")

    print(f"\nSending {len(batches)} emails ({len(eligible)} PDFs) to {to_email}")

    ok = 0
    for num, batch in enumerate(batches, 1):
        subject = f"{args.subject_prefix} - Email {num}/{len(batches)}"
        body = (
            f"Please find attached {len(batch)} DoorDash receipt PDFs.\n\n"
            f"Email {num} of {len(batches)}.\n"
            f"Total receipts in this submission: {len(eligible)}\n\n"
            f"{args.body_note}\n\n"
            f"Best regards"
        )

        msg = MIMEMultipart()
        msg["From"] = gmail_user
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        for pdf in batch:
            with open(pdf, "rb") as f:
                att = MIMEApplication(f.read(), _subtype="pdf")
                att.add_header("Content-Disposition", "attachment", filename=pdf.name)
                msg.attach(att)

        try:
            with smtplib.SMTP("smtp.gmail.com", 587) as srv:
                srv.starttls()
                srv.login(gmail_user, password)
                srv.send_message(msg)
            ok += 1
            logger.info("Sent %d/%d (%d PDFs)", num, len(batches), len(batch))
        except Exception as exc:
            logger.error("Failed %d/%d: %s", num, len(batches), exc)

        time.sleep(5)

    print(f"\nDone  sent={ok}/{len(batches)} emails  receipts={len(eligible)}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="doordash_receipts",
        description="DoorDash Receipt Scraper & Insurance Claim Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Workflow:
  1. Start Chrome:    make chrome
  2. Login to DoorDash and go to Orders page
  3. Scrape:          python doordash_receipts.py scrape
  4. Analyze:         python doordash_receipts.py analyze
  5. Verify:          python doordash_receipts.py verify
  6. Send:            python doordash_receipts.py send --password YOUR_APP_PW
        """,
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument(
        "-o",
        "--output",
        default="receipts",
        help="Receipt output directory (default: receipts)",
    )

    sub = p.add_subparsers(dest="command", required=True)

    # scrape
    sp = sub.add_parser("scrape", help="Download receipts from DoorDash")
    sp.add_argument("-n", "--max-orders", type=int, help="Max orders to process")

    # analyze
    sub.add_parser("analyze", help="Analyze spending from downloaded receipts")

    # verify
    sub.add_parser("verify", help="Check date coverage completeness")

    # send
    sp = sub.add_parser("send", help="Email receipts to insurance claims address")
    sp.add_argument("--password", help="Gmail app password (prompted if omitted)")
    sp.add_argument("--gmail-user", default="", help="Gmail address to send from")
    sp.add_argument("--to-email", default="", help="Claims email address")
    sp.add_argument(
        "--subject-prefix",
        default="Insurance Claim - DoorDash Receipts",
        help="Email subject prefix",
    )
    sp.add_argument(
        "--body-note",
        default="These receipts document necessary food delivery expenses.",
        help="Note to include in email body",
    )

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "scrape": cmd_scrape,
        "analyze": cmd_analyze,
        "verify": cmd_verify,
        "send": cmd_send,
    }
    dispatch[args.command](args)


if __name__ == "__main__":
    main()
