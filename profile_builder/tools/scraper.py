"""
Page fetching + clean-text extraction.

Prefers `trafilatura` (best boilerplate removal). Falls back to
requests + BeautifulSoup if trafilatura isn't installed or fails on a
given page. Every failure is caught and logged — a bad page should never
crash the pipeline, it should just be skipped.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

import requests

logger = logging.getLogger("profile_builder.scraper")

USER_AGENT = (
    "Mozilla/5.0 (compatible; ProfileBuilderBot/1.0; "
    "+https://example.com/bot-info)"
)
TIMEOUT_SECONDS = 10
MAX_CHARS = 8000  # cap extracted text so LLM prompts stay bounded


@dataclass
class ScrapedPage:
    url: str
    text: str
    ok: bool
    error: Optional[str] = None


def fetch_and_extract(url: str) -> ScrapedPage:
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        resp.raise_for_status()
    except requests.exceptions.Timeout:
        logger.warning("timeout fetching %s", url)
        return ScrapedPage(url=url, text="", ok=False, error="timeout")
    except requests.exceptions.RequestException as e:
        logger.warning("request error fetching %s: %s", url, e)
        return ScrapedPage(url=url, text="", ok=False, error=str(e))

    text = _extract_with_trafilatura(resp.text, url) or _extract_with_bs4(resp.text)

    if not text:
        logger.warning("no extractable text at %s", url)
        return ScrapedPage(url=url, text="", ok=False, error="empty_extraction")

    return ScrapedPage(url=url, text=text[:MAX_CHARS], ok=True)


def _extract_with_trafilatura(html: str, url: str) -> Optional[str]:
    try:
        import trafilatura
        text = trafilatura.extract(html, url=url, favor_precision=True)
        return text
    except ImportError:
        return None
    except Exception as e:
        logger.debug("trafilatura failed on %s: %s", url, e)
        return None


def _extract_with_bs4(html: str) -> Optional[str]:
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        text = " ".join(soup.get_text(separator=" ").split())
        return text or None
    except Exception as e:
        logger.debug("bs4 fallback failed: %s", e)
        return None
