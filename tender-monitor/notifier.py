"""
notifier.py - Telegram notification module.

Sends formatted alerts to a Telegram chat when a matching tender is found.
Includes retry logic, rate-limit awareness, and message length guard.
"""

import logging
import time
from typing import Optional

import requests

import config

logger = logging.getLogger(__name__)

# Telegram API base
_TG_BASE = "https://api.telegram.org/bot{token}/{method}"

# Telegram message length limit (chars)
_MAX_MSG_LEN = 4096


# ─────────────────────────────────────────────────────────────
# Low-level send
# ─────────────────────────────────────────────────────────────

def _send_message(text: str, retries: int = 3) -> bool:
    """
    POST a message to the Telegram Bot API.
    Returns True on success.
    """
    if config.TELEGRAM_BOT_TOKEN in ("YOUR_BOT_TOKEN_HERE", ""):
        logger.warning(
            "Telegram token not configured – notification skipped.\n"
            "Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in your environment."
        )
        return False

    url = _TG_BASE.format(token=config.TELEGRAM_BOT_TOKEN, method="sendMessage")
    payload = {
        "chat_id":    config.TELEGRAM_CHAT_ID,
        "text":       text[:_MAX_MSG_LEN],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    for attempt in range(1, retries + 1):
        try:
            resp = requests.post(url, json=payload, timeout=15)
            data = resp.json()

            if data.get("ok"):
                logger.info("Telegram message sent successfully")
                return True

            # Handle rate limiting (429 Too Many Requests)
            if resp.status_code == 429:
                retry_after = data.get("parameters", {}).get("retry_after", 10)
                logger.warning("Rate-limited by Telegram. Waiting %ds …", retry_after)
                time.sleep(retry_after)
                continue

            logger.error("Telegram API error: %s", data)
            return False

        except requests.exceptions.RequestException as exc:
            logger.error("Telegram request failed (attempt %d): %s", attempt, exc)
            if attempt < retries:
                time.sleep(5)

    return False


# ─────────────────────────────────────────────────────────────
# Message formatting
# ─────────────────────────────────────────────────────────────

def _format_alert(tender: dict, keywords: list[str]) -> str:
    """Build the Telegram alert message for a matching tender."""
    title        = tender.get("title", "N/A")
    company      = tender.get("company", "N/A")
    closing      = tender.get("closing_date", "N/A")
    publish      = tender.get("publish_date", "N/A")
    url          = tender.get("url", "")
    keyword_str  = ", ".join(f"<b>{k}</b>" for k in keywords)

    url_line = f'\n🔗 <a href="{url}">View Tender</a>' if url else ""

    return (
        "🚨 <b>SKK MIGAS TENDER ALERT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 <b>Title:</b> {title}\n"
        f"🏢 <b>Company:</b> {company}\n"
        f"📅 <b>Published:</b> {publish}\n"
        f"⏰ <b>Closing Date:</b> {closing}\n"
        f"🔍 <b>Keyword Match:</b> {keyword_str}"
        f"{url_line}\n"
        "━━━━━━━━━━━━━━━━━━━━━━"
    )


def _format_startup() -> str:
    return (
        "✅ <b>SKK Migas Tender Monitor</b> started.\n"
        f"Polling every <b>{config.POLL_INTERVAL_MINUTES}</b> minutes.\n"
        f"Target: <code>{config.TARGET_URL}</code>"
    )


def _format_summary(stats: dict) -> str:
    return (
        "📊 <b>Monitor Summary</b>\n"
        f"• Tenders seen: {stats.get('total_tenders', 0)}\n"
        f"• Alerts sent:  {stats.get('total_alerts', 0)}\n"
        f"• Last scan:    {stats.get('last_scan', 'never')}"
    )


# ─────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────

def send_tender_alert(tender: dict, matched_keywords: list[str]) -> bool:
    """Send a Telegram alert for a tender that matched keywords."""
    msg = _format_alert(tender, matched_keywords)
    logger.info(
        "Sending Telegram alert for tender '%s' (keywords: %s)",
        tender.get("title", ""),
        ", ".join(matched_keywords),
    )
    return _send_message(msg)


def send_startup_notification() -> bool:
    """Notify the Telegram chat that the monitor has started."""
    return _send_message(_format_startup())


def send_summary_notification(stats: dict) -> bool:
    """Send a periodic summary of what the monitor has found."""
    return _send_message(_format_summary(stats))


def verify_bot_config() -> bool:
    """
    Call the Telegram getMe endpoint to verify that the bot token
    is valid. Returns True if the bot is reachable.
    """
    if config.TELEGRAM_BOT_TOKEN in ("YOUR_BOT_TOKEN_HERE", ""):
        logger.warning("Telegram token not set – skipping bot verification")
        return False

    url = _TG_BASE.format(token=config.TELEGRAM_BOT_TOKEN, method="getMe")
    try:
        resp = requests.get(url, timeout=10)
        data = resp.json()
        if data.get("ok"):
            bot = data["result"]
            logger.info(
                "Telegram bot verified: @%s (%s)",
                bot.get("username"), bot.get("first_name")
            )
            return True
        else:
            logger.error("Telegram bot verification failed: %s", data)
            return False
    except Exception as exc:
        logger.error("Telegram bot verification error: %s", exc)
        return False
