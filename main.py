"""
main.py - Orchestrator and scheduler for the SKK Migas Tender Monitor.

Flow for every scan cycle:
  1. Scrape tenders from the CIVD portal
  2. For each new tender: check keywords
  3. If match found → send Telegram alert + store alert record
  4. Export updated CSV
  5. Print dashboard summary to terminal

Run:
  python main.py               # start scheduler (runs forever)
  python main.py --once        # single scan then exit
  python main.py --test-notif  # send a test Telegram message
  python main.py --export      # export CSV and exit
  python main.py --stats       # print DB stats and exit
"""

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import schedule

import config
import storage
import scraper
import notifier
from keywords import load_keywords, find_matches

# ─────────────────────────────────────────────────────────────
# Logging setup
# ─────────────────────────────────────────────────────────────

def setup_logging() -> None:
    """Configure root logger to write to both stdout and a rotating file."""
    import logging.handlers

    fmt = "%(asctime)s [%(levelname)-8s] %(name)s – %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    root = logging.getLogger()
    root.setLevel(getattr(logging, config.LOG_LEVEL.upper(), logging.INFO))

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(logging.Formatter(fmt, datefmt))
    root.addHandler(ch)

    # Rotating file handler (10 MB × 5 backups)
    fh = logging.handlers.RotatingFileHandler(
        config.LOG_FILE, maxBytes=10 * 1024 * 1024, backupCount=5,
        encoding="utf-8"
    )
    fh.setFormatter(logging.Formatter(fmt, datefmt))
    root.addHandler(fh)


logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# Terminal dashboard
# ─────────────────────────────────────────────────────────────

def print_dashboard(
    tenders: list[dict],
    new_count: int,
    alert_count: int,
    stats: dict,
) -> None:
    """Print a coloured summary table to the terminal."""
    CYAN   = "\033[96m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    RED    = "\033[91m"
    RESET  = "\033[0m"
    BOLD   = "\033[1m"
    LINE   = "─" * 70

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{BOLD}{CYAN}{'═'*70}{RESET}")
    print(f"{BOLD}{CYAN}  SKK MIGAS CIVD TENDER MONITOR  │  {now}{RESET}")
    print(f"{CYAN}{'═'*70}{RESET}")

    print(
        f"  {BOLD}Total in DB:{RESET} {stats['total_tenders']}   "
        f"{BOLD}Alerts sent:{RESET} {stats['total_alerts']}   "
        f"{BOLD}New this scan:{RESET} {GREEN}{new_count}{RESET}   "
        f"{BOLD}Matched:{RESET} {RED}{alert_count}{RESET}"
    )
    print(f"  {BOLD}Last scan:{RESET} {stats['last_scan']}")
    print(f"{CYAN}{LINE}{RESET}")

    if tenders:
        print(f"  {BOLD}{'Title':<45} {'Closing Date':<14}{RESET}")
        print(f"  {LINE}")
        for t in tenders[:15]:  # show max 15 rows
            title   = (t.get("title", "N/A") or "")[:44]
            closing = (t.get("closing_date", "") or "")[:13]
            print(f"  {title:<45} {closing:<14}")
        if len(tenders) > 15:
            print(f"  … and {len(tenders)-15} more")
    else:
        print(f"  {YELLOW}No tenders retrieved this scan.{RESET}")

    print(f"{CYAN}{'═'*70}{RESET}\n")


# ─────────────────────────────────────────────────────────────
# Core scan cycle
# ─────────────────────────────────────────────────────────────

def run_scan() -> None:
    """Execute one full scan-detect-notify cycle."""
    logger.info("═══ Starting scan cycle ═══")
    keywords = load_keywords()
    logger.info("Loaded %d keywords: %s", len(keywords), keywords)

    # ── 1. Scrape ──────────────────────────────────────────────
    tenders = scraper.scrape_tenders()
    logger.info("Scraped %d tenders", len(tenders))

    new_count   = 0
    alert_count = 0

    # ── 2. Process each tender ─────────────────────────────────
    for tender in tenders:
        tid = tender.get("id", "")
        if not tid:
            logger.debug("Tender has no ID – skipping: %s", tender)
            continue

        is_new = not storage.tender_exists(tid)
        storage.save_tender(tender)

        if is_new:
            new_count += 1

        # ── 3. Keyword matching ────────────────────────────────
        matches = find_matches(tender, keywords)
        if matches:
            logger.info(
                "MATCH: '%s' → keywords: %s",
                tender.get("title", ""), matches
            )
            # Only alert once per tender
            if not storage.alert_already_sent(tid):
                success = notifier.send_tender_alert(tender, matches)
                if success:
                    storage.record_alert(tid, matches)
                    alert_count += 1
            else:
                logger.debug("Alert already sent for %s – skipping", tid)

    # ── 4. Export CSV ──────────────────────────────────────────
    try:
        storage.export_to_csv()
    except Exception as exc:
        logger.error("CSV export failed: %s", exc)

    # ── 5. Dashboard ───────────────────────────────────────────
    stats = storage.get_stats()
    print_dashboard(tenders, new_count, alert_count, stats)

    logger.info(
        "Scan complete – %d tenders scraped, %d new, %d alerts sent",
        len(tenders), new_count, alert_count
    )


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="SKK Migas CIVD Tender Monitor"
    )
    p.add_argument(
        "--once", action="store_true",
        help="Run a single scan then exit"
    )
    p.add_argument(
        "--test-notif", action="store_true",
        help="Send a test Telegram message and exit"
    )
    p.add_argument(
        "--export", action="store_true",
        help="Export current DB to CSV and exit"
    )
    p.add_argument(
        "--stats", action="store_true",
        help="Print DB statistics and exit"
    )
    return p.parse_args()


# ─────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────

def main() -> None:
    setup_logging()
    args = parse_args()

    logger.info("SKK Migas Tender Monitor starting …")
    storage.init_db()

    # ── One-shot commands ──────────────────────────────────────
    if args.test_notif:
        ok = notifier.send_startup_notification()
        print("✅ Test notification sent!" if ok else "❌ Notification failed – check token/chat_id")
        sys.exit(0 if ok else 1)

    if args.export:
        path = storage.export_to_csv()
        print(f"✅ Exported to {path}")
        sys.exit(0)

    if args.stats:
        s = storage.get_stats()
        print(f"Total tenders: {s['total_tenders']}")
        print(f"Total alerts:  {s['total_alerts']}")
        print(f"Last scan:     {s['last_scan']}")
        sys.exit(0)

    if args.once:
        run_scan()
        sys.exit(0)

    # ── Continuous scheduler ───────────────────────────────────
    notifier.verify_bot_config()
    notifier.send_startup_notification()

    # Run immediately on startup, then every N minutes
    run_scan()

    schedule.every(config.POLL_INTERVAL_MINUTES).minutes.do(run_scan)
    logger.info(
        "Scheduler active – scanning every %d minutes. Press Ctrl+C to stop.",
        config.POLL_INTERVAL_MINUTES
    )

    try:
        while True:
            schedule.run_pending()
            time.sleep(30)  # check scheduler every 30 s
    except KeyboardInterrupt:
        logger.info("Monitor stopped by user.")
        print("\n👋 Monitor stopped.")


if __name__ == "__main__":
    main()
