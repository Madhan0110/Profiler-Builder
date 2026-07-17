"""
Free web search wrapper.

Uses the `duckduckgo-search` (ddgs) package, which requires no API key.
Wrapped behind a small interface so it can be swapped for Bing/Serper/etc.
without touching the rest of the pipeline.
"""
from __future__ import annotations

import time
import logging
from dataclasses import dataclass
from typing import List

logger = logging.getLogger("profile_builder.search")


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


class SearchTool:
    """Abstract interface — implement `search()` to swap providers."""

    def search(self, query: str, max_results: int = 5) -> List[SearchResult]:
        raise NotImplementedError


class DuckDuckGoSearch(SearchTool):
    def __init__(self, max_retries: int = 2, backoff_seconds: float = 2.0):
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        try:
            from ddgs import DDGS  # newer package name
            self._DDGS = DDGS
        except ImportError:
            try:
                from duckduckgo_search import DDGS  # legacy package name
                self._DDGS = DDGS
            except ImportError as e:
                raise ImportError(
                    "Install a search backend: pip install ddgs"
                ) from e

    def search(self, query: str, max_results: int = 5) -> List[SearchResult]:
        for attempt in range(1, self.max_retries + 1):
            try:
                with self._DDGS() as ddgs:
                    raw = list(ddgs.text(query, max_results=max_results))
                results = [
                    SearchResult(
                        title=r.get("title", ""),
                        url=r.get("href") or r.get("url", ""),
                        snippet=r.get("body", ""),
                    )
                    for r in raw
                    if r.get("href") or r.get("url")
                ]
                logger.info("search query=%r -> %d results", query, len(results))
                return results
            except Exception as e:
                logger.warning(
                    "search attempt %d/%d failed for %r: %s",
                    attempt, self.max_retries, query, e,
                )
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * attempt)
        logger.error("search failed after %d attempts for %r; returning []",
                     self.max_retries, query)
        return []


class NullSearch(SearchTool):
    """Fallback used automatically if no search backend is installed/reachable,
    so the pipeline degrades gracefully instead of crashing."""

    def search(self, query: str, max_results: int = 5) -> List[SearchResult]:
        logger.warning("NullSearch active — no results for query=%r", query)
        return []


def get_default_search_tool() -> SearchTool:
    try:
        return DuckDuckGoSearch()
    except ImportError:
        logger.warning("No search backend installed; falling back to NullSearch")
        return NullSearch()
