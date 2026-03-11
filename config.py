"""
config.py - Central configuration for SKK Migas Tender Monitor
All settings can be overridden via environment variables.
"""

import os
from pathlib import Path

# ─────────────────────────────────────────────────────────────
# Base paths
# ─────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR  = BASE_DIR / "logs"
DATA_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)

# ─────────────────────────────────────────────────────────────
# Telegram
# ─────────────────────────────────────────────────────────────
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8629155746:AAEAo_WbenLYwlV4TlLzP9KZzEu6uioxd_w")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID",   "471124166")

# ─────────────────────────────────────────────────────────────
# Target website
# ─────────────────────────────────────────────────────────────
TARGET_URL    = "https://civdmigas.skkmigas.go.id/vnd/index.jwebs#bid"
BASE_URL      = "https://civdmigas.skkmigas.go.id"

# Known API endpoints (discovered by inspecting network requests)
API_ENDPOINTS = [
    "/vnd/api/bid/list",
    "/vnd/api/tender/list",
    "/api/bid/list",
    "/api/tender/list",
    "/vnd/bid/list",
]

# ─────────────────────────────────────────────────────────────
# Scheduler
# ─────────────────────────────────────────────────────────────
POLL_INTERVAL_MINUTES = int(os.getenv("POLL_INTERVAL_MINUTES", "5"))

# ─────────────────────────────────────────────────────────────
# Storage
# ─────────────────────────────────────────────────────────────
DB_PATH       = DATA_DIR / "tenders.db"
CSV_EXPORT    = DATA_DIR / "tenders_export.csv"
KEYWORDS_FILE = BASE_DIR / "keywords.txt"

# ─────────────────────────────────────────────────────────────
# Scraper / Browser
# ─────────────────────────────────────────────────────────────
PAGE_LOAD_TIMEOUT   = int(os.getenv("PAGE_LOAD_TIMEOUT",   "30000"))   # ms
NETWORK_IDLE_WAIT   = int(os.getenv("NETWORK_IDLE_WAIT",   "5000"))    # ms
REQUEST_TIMEOUT     = int(os.getenv("REQUEST_TIMEOUT",     "30"))      # seconds
MAX_RETRIES         = int(os.getenv("MAX_RETRIES",         "3"))
RETRY_DELAY         = int(os.getenv("RETRY_DELAY",         "5"))       # seconds

# ─────────────────────────────────────────────────────────────
# Logging
# ─────────────────────────────────────────────────────────────
LOG_LEVEL  = os.getenv("LOG_LEVEL", "INFO")
LOG_FILE   = LOG_DIR / "monitor.log"

# ─────────────────────────────────────────────────────────────
# Playwright browser settings
# ─────────────────────────────────────────────────────────────
BROWSER_HEADLESS    = True
BROWSER_SLOW_MO     = 0         # ms – set >0 to slow down for debugging
VIEWPORT            = {"width": 1280, "height": 800}

# User-agent that mimics a real browser to avoid bot detection
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

# ─────────────────────────────────────────────────────────────
# CSV export columns (order matters)
# ─────────────────────────────────────────────────────────────
CSV_COLUMNS = [
    "id", "title", "company", "publish_date",
    "closing_date", "url", "matched_keywords", "found_at"
]
