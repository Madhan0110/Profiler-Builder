"""
Planner agent.

Given a person's name and context (e.g. "CEO of Microsoft"), produce a set
of targeted search queries that together cover every section of the
profile schema. This is deliberately template-driven rather than a raw
LLM call — it's fast, free, reproducible, and covers the required schema
sections by construction. If an LLM backend is available, the planner
asks it for 1-2 *additional* context-specific queries on top of the
template set (e.g. picking up on industry-specific angles).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import List

from tools.llm import LLMClient, HeuristicLLM

logger = logging.getLogger("profile_builder.planner")


@dataclass
class PlannedQuery:
    query: str
    target_field: str  # which profile section this query is meant to feed


class PlannerAgent:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def plan(self, name: str, context: str) -> List[PlannedQuery]:
        queries = [
            PlannedQuery(f"{name} biography", "biography"),
            PlannedQuery(f"{name} {context} education university", "education"),
            PlannedQuery(f"{name} career timeline history", "career_timeline"),
            PlannedQuery(f"{name} {context} current role", "basic_details"),
            PlannedQuery(f"{name} lives in current residence city", "basic_details"),
            PlannedQuery(f"{name} net worth", "estimated_net_worth"),
            PlannedQuery(f"{name} news 2026", "recent_news"),
            PlannedQuery(f"{name} interests hobbies philanthropy", "interests"),
        ]

        extra = self._llm_extra_queries(name, context)
        queries.extend(extra)

        logger.info(
            "planned %d queries for name=%r context=%r", len(queries), name, context
        )
        for q in queries:
            logger.debug("  query=%r -> field=%s", q.query, q.target_field)
        return queries

    def _llm_extra_queries(self, name: str, context: str) -> List[PlannedQuery]:
        if isinstance(self.llm, HeuristicLLM):
            # No model available — skip the creative-query step, the
            # template queries above already cover the required schema.
            return []
        system = (
            "You are a research planning assistant. Given a person's name and "
            "context, output ONLY a JSON object: "
            '{"queries": ["...", "..."]} '
            "with 1 to 2 additional, highly specific web search queries (not "
            "already obvious ones like 'X biography') that would surface "
            "distinctive, hard-to-find public information about this person "
            "relevant to a professional profile. No commentary, JSON only."
        )
        user = f"Name: {name}\nContext: {context}"
        result = self.llm.generate_json(system, user)
        if not result or "queries" not in result:
            return []
        extra_queries = result.get("queries", [])[:2]
        return [PlannedQuery(q, "recent_news") for q in extra_queries if isinstance(q, str)]
