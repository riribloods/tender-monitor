"""
scraper.py - Web scraper for the SKK Migas CIVD tender portal.

Strategy (in order of preference):
  1. Intercept XHR/Fetch API calls made by the page with Playwright
     → fastest, most structured data
  2. Parse the rendered DOM after JavaScript finishes loading
     → fallback when API interception yields nothing
  3. Direct API endpoint probing (common REST patterns)
     → last resort

The page uses JavaScript/AJAX so a headless browser is mandatory.
"""

import json
import logging
import re
import time
import hashlib
from typing import Optional
from datetime import datetime

import requests
from playwright.sync_api import sync_playwright, Page, Request, Response

import config

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────

def _make_id(tender: dict) -> str:
    """
    Generate a stable, unique ID for a tender using its title + closing date.
    Falls back to an MD5 of all fields if those are missing.
    """
    seed = tender.get("id") or (
        str(tender.get("title", "")) + str(tender.get("closing_date", ""))
    )
    if not seed.strip():
        seed = json.dumps(tender, sort_keys=True)
    return hashlib.md5(seed.encode()).hexdigest()


def _normalise(raw: dict) -> dict:
    """
    Map arbitrary API field names to our standard schema:
      id, title, company, publish_date, closing_date, url
    """
    # Common field-name aliases seen in Indonesian government portals
    title = (
        raw.get("title") or raw.get("nama_tender") or raw.get("judul")
        or raw.get("name") or raw.get("tender_name") or ""
    )
    company = (
        raw.get("company") or raw.get("perusahaan") or raw.get("vendor")
        or raw.get("company_name") or raw.get("nama_perusahaan") or ""
    )
    publish = (
        raw.get("publish_date") or raw.get("tanggal_publish")
        or raw.get("published_at") or raw.get("tgl_publish")
        or raw.get("created_at") or ""
    )
    closing = (
        raw.get("closing_date") or raw.get("tanggal_tutup")
        or raw.get("deadline") or raw.get("tgl_tutup")
        or raw.get("close_date") or ""
    )
    url = (
        raw.get("url") or raw.get("link") or raw.get("detail_url") or ""
    )
    # Build absolute URL if relative
    if url and not url.startswith("http"):
        url = config.BASE_URL + ("" if url.startswith("/") else "/") + url

    tender = {
        "title":        title.strip(),
        "company":      company.strip(),
        "publish_date": publish.strip(),
        "closing_date": closing.strip(),
        "url":          url.strip(),
    }
    tender["id"] = raw.get("id") or raw.get("bid_id") or _make_id(tender)
    return tender


# ─────────────────────────────────────────────────────────────
# Strategy 1 – Intercept API calls with Playwright
# ─────────────────────────────────────────────────────────────

def _scrape_via_interception() -> list[dict]:
    """
    Launch a headless Chromium browser, navigate to the target page,
    and capture every JSON response that looks like a tender list.
    """
    captured: list[dict] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=config.BROWSER_HEADLESS,
            slow_mo=config.BROWSER_SLOW_MO,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
            ],
        )
        context = browser.new_context(
            viewport=config.VIEWPORT,
            user_agent=config.USER_AGENT,
            java_script_enabled=True,
        )
        page = context.new_page()

        # ── Intercept every JSON response ──────────────────────
        def handle_response(response: Response) -> None:
            try:
                ct = response.headers.get("content-type", "")
                if "json" not in ct:
                    return
                body = response.json()
                tenders = _extract_list_from_json(body)
                if tenders:
                    logger.info(
                        "Intercepted %d tenders from %s",
                        len(tenders), response.url
                    )
                    captured.extend(tenders)
            except Exception:
                pass  # non-JSON or read error – ignore

        page.on("response", handle_response)

        # ── Navigate ───────────────────────────────────────────
        logger.info("Navigating to %s", config.TARGET_URL)
        try:
            page.goto(
                config.TARGET_URL,
                timeout=config.PAGE_LOAD_TIMEOUT,
                wait_until="networkidle",
            )
        except Exception as exc:
            logger.warning("Navigation warning (non-fatal): %s", exc)

        # Give XHR calls a moment to complete
        page.wait_for_timeout(config.NETWORK_IDLE_WAIT)

        # ── Scroll to trigger lazy-loaded content ──────────────
        try:
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            page.wait_for_timeout(2000)
        except Exception:
            pass

        # ── If interception yielded nothing, parse the DOM ─────
        if not captured:
            logger.info("No API responses intercepted – falling back to DOM parse")
            captured = _parse_dom(page)

        browser.close()

    return [_normalise(t) for t in captured]


# ─────────────────────────────────────────────────────────────
# Strategy 2 – Parse rendered DOM
# ─────────────────────────────────────────────────────────────

def _parse_dom(page: Page) -> list[dict]:
    """
    Parse the rendered page HTML with BeautifulSoup.
    Looks for common table/card patterns used in Indonesian govt portals.
    """
    from bs4 import BeautifulSoup

    html = page.content()
    soup = BeautifulSoup(html, "html.parser")
    tenders: list[dict] = []

    # ── Try table rows ─────────────────────────────────────────
    tables = soup.select("table")
    for table in tables:
        headers = [th.get_text(strip=True).lower() for th in table.select("th")]
        rows = table.select("tbody tr")
        if not rows:
            rows = table.select("tr")[1:]  # skip header row

        for row in rows:
            cells = [td.get_text(strip=True) for td in row.select("td")]
            if len(cells) < 2:
                continue
            link_tag = row.select_one("a[href]")
            href = link_tag["href"] if link_tag else ""

            tender = _map_cells_to_tender(headers, cells, href)
            if tender.get("title"):
                tenders.append(tender)

    if tenders:
        logger.info("DOM parse (table): found %d tenders", len(tenders))
        return tenders

    # ── Try card/list items ────────────────────────────────────
    cards = soup.select(
        "[class*='tender'], [class*='bid'], [class*='card'], "
        "[class*='item'], [class*='list-item']"
    )
    for card in cards:
        text = card.get_text(" ", strip=True)
        link = card.select_one("a[href]")
        href = link["href"] if link else ""
        title_el = card.select_one(
            "h1,h2,h3,h4,h5,h6,[class*='title'],[class*='name']"
        )
        title = title_el.get_text(strip=True) if title_el else text[:120]
        if title:
            tenders.append({"title": title, "url": href})

    logger.info("DOM parse (cards): found %d tenders", len(cards))
    return tenders


def _map_cells_to_tender(headers: list, cells: list, href: str) -> dict:
    """Map table cells to tender fields using header names as hints."""
    t: dict = {"url": href}
    for i, cell in enumerate(cells):
        h = headers[i] if i < len(headers) else ""
        if any(k in h for k in ["title", "judul", "nama", "name", "tender"]):
            t["title"] = cell
        elif any(k in h for k in ["company", "vendor", "perusahaan"]):
            t["company"] = cell
        elif any(k in h for k in ["publish", "terbit", "posting"]):
            t["publish_date"] = cell
        elif any(k in h for k in ["close", "tutup", "deadline", "akhir"]):
            t["closing_date"] = cell
        elif i == 0 and "title" not in t:
            t["title"] = cell  # First column as title fallback
    return t


# ─────────────────────────────────────────────────────────────
# Strategy 3 – Probe known API endpoints directly
# ─────────────────────────────────────────────────────────────

def _scrape_via_direct_api() -> list[dict]:
    """
    Try a list of common REST API endpoints used by Indonesian e-procurement
    systems. Returns normalised tenders if any endpoint responds.
    """
    session = requests.Session()
    session.headers.update({
        "User-Agent": config.USER_AGENT,
        "Accept": "application/json",
        "Referer": config.TARGET_URL,
        "X-Requested-With": "XMLHttpRequest",
    })

    for path in config.API_ENDPOINTS:
        url = config.BASE_URL + path
        try:
            resp = session.get(url, timeout=config.REQUEST_TIMEOUT)
            if resp.status_code == 200 and "json" in resp.headers.get("content-type", ""):
                body = resp.json()
                tenders = _extract_list_from_json(body)
                if tenders:
                    logger.info("Direct API hit on %s – %d tenders", url, len(tenders))
                    return [_normalise(t) for t in tenders]
        except Exception as exc:
            logger.debug("API probe %s failed: %s", url, exc)

    return []


# ─────────────────────────────────────────────────────────────
# JSON list extractor
# ─────────────────────────────────────────────────────────────

def _extract_list_from_json(body) -> list[dict]:
    """
    Recursively search a JSON body for a list of dicts that looks like
    a tender listing (must have at least 2 string fields).
    """
    if isinstance(body, list) and body and isinstance(body[0], dict):
        if _looks_like_tenders(body):
            return body

    if isinstance(body, dict):
        # Check common wrapper keys
        for key in ["data", "items", "results", "tenders", "bids",
                    "list", "content", "records", "rows"]:
            if key in body:
                result = _extract_list_from_json(body[key])
                if result:
                    return result
        # Recurse into all values
        for val in body.values():
            result = _extract_list_from_json(val)
            if result:
                return result

    return []


def _looks_like_tenders(items: list) -> bool:
    """Heuristic: a list of dicts with 2+ string fields likely contains tenders."""
    if not items:
        return False
    sample = items[0]
    string_fields = sum(1 for v in sample.values() if isinstance(v, str) and len(v) > 1)
    return string_fields >= 2


# ─────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────

def scrape_tenders(retries: int = config.MAX_RETRIES) -> list[dict]:
    """
    Main entry point. Tries all strategies in sequence and returns
    a normalised list of tenders.  Retries on transient errors.
    """
    for attempt in range(1, retries + 1):
        try:
            logger.info("Scrape attempt %d/%d", attempt, retries)

            # Try direct API first (fast, no browser needed)
            tenders = _scrape_via_direct_api()
            if tenders:
                return tenders

            # Fall back to Playwright (handles JS-rendered pages)
            tenders = _scrape_via_interception()
            if tenders:
                return tenders

            logger.warning("No tenders found on attempt %d", attempt)

        except Exception as exc:
            logger.error("Scrape attempt %d failed: %s", attempt, exc, exc_info=True)

        if attempt < retries:
            logger.info("Retrying in %ds ...", config.RETRY_DELAY)
            time.sleep(config.RETRY_DELAY)

    logger.error("All %d scrape attempts failed", retries)
    return []
