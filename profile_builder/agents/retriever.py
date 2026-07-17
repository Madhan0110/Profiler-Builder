"""
Retriever agent.

Executes each planned query via the SearchTool, then fetches + extracts
clean text for the top results of each query via the scraper tool.
Everything is cached (search results and page text) so re-running the
same person is fast and doesn't hammer the search engine or target sites.

Failures at any stage (empty search results, unreachable pages, timeouts)
are logged and skipped — they never crash the pipeline.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List

from agents.planner import PlannedQuery
from tools.cache import Cache
from tools.scraper import fetch_and_extract, ScrapedPage
from tools.search import SearchTool, SearchResult

logger = logging.getLogger("profile_builder.retriever")

RESULTS_PER_QUERY = 4
MAX_PAGES_PER_QUERY = 3  # cap actual fetches to stay fast/polite


@dataclass
class RetrievedDocument:
    url: str
    title: str
    text: str
    target_field: str
    query: str


class RetrieverAgent:
    def __init__(self, search_tool: SearchTool, cache: Cache):
        self.search_tool = search_tool
        self.cache = cache

    def retrieve(self, queries: List[PlannedQuery]) -> List[RetrievedDocument]:
        documents: List[RetrievedDocument] = []
        seen_urls = set()

        for pq in queries:
            results = self._search_cached(pq.query)
            if not results:
                logger.warning("no search results for query=%r", pq.query)
                continue

            fetched = 0
            for r in results:
                if fetched >= MAX_PAGES_PER_QUERY:
                    break
                if r.url in seen_urls:
                    continue
                seen_urls.add(r.url)

                page = self._fetch_cached(r.url)
                if not page.ok or not page.text:
                    logger.info("skipping unreachable/empty page: %s", r.url)
                    continue

                documents.append(
                    RetrievedDocument(
                        url=r.url,
                        title=r.title,
                        text=page.text,
                        target_field=pq.target_field,
                        query=pq.query,
                    )
                )
                fetched += 1

        logger.info("retrieved %d usable documents across %d queries",
                    len(documents), len(queries))
        return documents

    def _search_cached(self, query: str) -> List[SearchResult]:
        cached = self.cache.get("search", query)
        if cached is not None:
            logger.debug("cache hit: search %r", query)
            return [SearchResult(**c) for c in cached]

        results = self.search_tool.search(query, max_results=RESULTS_PER_QUERY)
        self.cache.set(
            "search", query,
            [{"title": r.title, "url": r.url, "snippet": r.snippet} for r in results],
        )
        return results

    def _fetch_cached(self, url: str) -> ScrapedPage:
        cached = self.cache.get("page", url)
        if cached is not None:
            logger.debug("cache hit: page %s", url)
            return ScrapedPage(**cached)

        page = fetch_and_extract(url)
        self.cache.set(
            "page", url,
            {"url": page.url, "text": page.text, "ok": page.ok, "error": page.error},
        )
        return page
