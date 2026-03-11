"""
storage.py - Persistent storage layer using SQLite + CSV export.

Responsibilities:
  • Store every tender seen (prevent duplicate Telegram alerts)
  • Track which tenders triggered alerts
  • Export data to CSV for analysis
"""

import sqlite3
import csv
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

import config

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# Database initialisation
# ─────────────────────────────────────────────────────────────

def get_connection() -> sqlite3.Connection:
    """Return a thread-safe SQLite connection with WAL journal mode."""
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    """Create tables if they don't exist yet."""
    conn = get_connection()
    with conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS tenders (
                id              TEXT PRIMARY KEY,
                title           TEXT,
                company         TEXT,
                publish_date    TEXT,
                closing_date    TEXT,
                url             TEXT,
                raw_json        TEXT,
                found_at        TEXT DEFAULT (datetime('now','localtime'))
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                tender_id       TEXT NOT NULL,
                matched_keywords TEXT,
                sent_at         TEXT DEFAULT (datetime('now','localtime')),
                FOREIGN KEY (tender_id) REFERENCES tenders(id)
            );

            CREATE INDEX IF NOT EXISTS idx_tenders_found
                ON tenders(found_at);
        """)
    conn.close()
    logger.info("Database initialised at %s", config.DB_PATH)


# ─────────────────────────────────────────────────────────────
# Tender operations
# ─────────────────────────────────────────────────────────────

def tender_exists(tender_id: str) -> bool:
    """Return True if this tender ID is already stored."""
    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM tenders WHERE id = ?", (tender_id,)
    ).fetchone()
    conn.close()
    return row is not None


def save_tender(tender: dict) -> None:
    """Insert a new tender record (ignores duplicates silently)."""
    import json
    conn = get_connection()
    with conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO tenders
                (id, title, company, publish_date, closing_date, url, raw_json)
            VALUES
                (:id, :title, :company, :publish_date, :closing_date, :url, :raw_json)
            """,
            {
                "id":           tender.get("id", ""),
                "title":        tender.get("title", ""),
                "company":      tender.get("company", ""),
                "publish_date": tender.get("publish_date", ""),
                "closing_date": tender.get("closing_date", ""),
                "url":          tender.get("url", ""),
                "raw_json":     json.dumps(tender, ensure_ascii=False),
            },
        )
    conn.close()


def alert_already_sent(tender_id: str) -> bool:
    """Return True if a Telegram alert was already sent for this tender."""
    conn = get_connection()
    row = conn.execute(
        "SELECT 1 FROM alerts WHERE tender_id = ?", (tender_id,)
    ).fetchone()
    conn.close()
    return row is not None


def record_alert(tender_id: str, matched_keywords: list[str]) -> None:
    """Record that an alert was sent for this tender."""
    conn = get_connection()
    with conn:
        conn.execute(
            """
            INSERT INTO alerts (tender_id, matched_keywords)
            VALUES (?, ?)
            """,
            (tender_id, ", ".join(matched_keywords)),
        )
    conn.close()
    logger.debug("Alert recorded for tender_id=%s", tender_id)


# ─────────────────────────────────────────────────────────────
# CSV export
# ─────────────────────────────────────────────────────────────

def export_to_csv(filepath: Optional[Path] = None) -> Path:
    """
    Export all tenders (with their alert keywords) to a CSV file.
    Returns the path of the written file.
    """
    filepath = filepath or config.CSV_EXPORT
    conn = get_connection()
    rows = conn.execute(
        """
        SELECT
            t.id,
            t.title,
            t.company,
            t.publish_date,
            t.closing_date,
            t.url,
            a.matched_keywords,
            t.found_at
        FROM tenders t
        LEFT JOIN alerts a ON a.tender_id = t.id
        ORDER BY t.found_at DESC
        """
    ).fetchall()
    conn.close()

    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=config.CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(dict(row))

    logger.info("Exported %d tenders to %s", len(rows), filepath)
    return filepath


# ─────────────────────────────────────────────────────────────
# Stats
# ─────────────────────────────────────────────────────────────

def get_stats() -> dict:
    """Return summary statistics for the dashboard."""
    conn = get_connection()
    total   = conn.execute("SELECT COUNT(*) FROM tenders").fetchone()[0]
    alerted = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
    latest  = conn.execute(
        "SELECT found_at FROM tenders ORDER BY found_at DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return {
        "total_tenders": total,
        "total_alerts":  alerted,
        "last_scan":     latest[0] if latest else "never",
    }
