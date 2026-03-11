"""
keywords.py - Keyword loading and matching engine.

Reads keywords.txt at runtime (no restart needed after edits).
Matching is case-insensitive and checks both the tender title and
any description/summary field present in the scraped data.
"""

import logging
import re
from pathlib import Path

import config

logger = logging.getLogger(__name__)


def load_keywords() -> list[str]:
    """
    Read keywords from keywords.txt.
    Strips comments (lines starting with #) and blank lines.
    Returns list of lowercase keyword strings.
    """
    path: Path = config.KEYWORDS_FILE
    if not path.exists():
        logger.warning("keywords.txt not found at %s – using empty list", path)
        return []

    keywords: list[str] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            # Skip comments and blank lines
            if not stripped or stripped.startswith("#"):
                continue
            keywords.append(stripped.lower())

    logger.debug("Loaded %d keywords from %s", len(keywords), path)
    return keywords


def find_matches(tender: dict, keywords: list[str]) -> list[str]:
    """
    Check if any keyword appears in the tender's searchable text fields.
    Returns a (deduplicated, sorted) list of matching keywords.

    Searched fields (in order of importance):
      title, description, company, notes
    """
    # Build one concatenated search string from all text fields
    fields_to_search = [
        tender.get("title", ""),
        tender.get("description", ""),
        tender.get("summary", ""),
        tender.get("notes", ""),
        tender.get("scope", ""),
        # company name occasionally contains work type info
        tender.get("company", ""),
    ]
    search_text = " ".join(str(f) for f in fields_to_search if f).lower()

    matched: list[str] = []
    for kw in keywords:
        # Use word-boundary match for short keywords (≤ 3 chars) to reduce
        # false positives (e.g. "ROV" should not match "PROVEN")
        if len(kw) <= 3:
            pattern = r"\b" + re.escape(kw) + r"\b"
        else:
            pattern = re.escape(kw)

        if re.search(pattern, search_text, re.IGNORECASE):
            matched.append(kw)

    # Return original-casing versions from the file for display
    return sorted(set(matched))
