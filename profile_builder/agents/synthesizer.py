"""
Synthesizer agent.

Merges the raw ExtractedFact list from the Extractor into the final
Profile object. This is where conflict handling and confidence scoring
actually happen:

- Single-value fields (nationality, current_role, net_worth, ...):
  group near-duplicate values, take the most-agreed-upon one as primary,
  and attach any materially different values as `conflicting_values` so
  the reader sees both instead of a silently-picked winner.
- List fields (education, interests, career_timeline, recent_news):
  dedupe near-duplicates, keep all distinct items with their sources.
- Confidence: HIGH if 2+ distinct sources agree on the same value,
  MEDIUM if only 1 source but it looks authoritative, LOW if sources
  conflict, NONE if nothing was found at all.
"""
from __future__ import annotations

import logging
import re
from collections import defaultdict
from datetime import datetime, timezone
from difflib import SequenceMatcher
from typing import Dict, List

from schemas.profile import (
    BasicDetails, CareerEvent, Confidence, Profile, Source, SourcedValue,
    not_available,
)
from agents.extractor import ExtractedFact

logger = logging.getLogger("profile_builder.synthesizer")

SIMILARITY_THRESHOLD = 0.55  # values above this are treated as "the same"

SINGLE_VALUE_FIELDS = {
    "nationality", "current_role", "industry", "current_city",
    "current_country", "net_worth", "executive_summary", "biography",
}
LIST_FIELDS = {"education", "interest", "recent_news"}


class SynthesizerAgent:
    def synthesize(
        self, facts: List[ExtractedFact], name: str, context: str
    ) -> Profile:
        by_field: Dict[str, List[ExtractedFact]] = defaultdict(list)
        for f in facts:
            by_field[f.field_name].append(f)

        profile = Profile(name=name, context=context)
        profile.generated_at = datetime.now(timezone.utc).isoformat()

        profile.basic_details = BasicDetails(
            full_name=SourcedValue(value=name, sources=[], confidence=Confidence.HIGH),
            nationality=self._merge_single(by_field.get("nationality", [])),
            current_role=self._merge_single(by_field.get("current_role", [])),
            industry=self._merge_single(by_field.get("industry", [])),
            current_city=self._merge_single(by_field.get("current_city", [])),
            current_country=self._merge_single(by_field.get("current_country", [])),
        )

        profile.executive_summary = self._merge_single(
            by_field.get("executive_summary", []) or by_field.get("biography", [])[:1]
        )
        profile.biography = self._merge_longest(by_field.get("biography", []))
        profile.estimated_net_worth = self._merge_single(
            by_field.get("net_worth", []), field_name="net_worth"
        )

        profile.career_timeline = self._build_career_timeline(
            by_field.get("career_event", [])
        )
        profile.education = self._dedupe_list(by_field.get("education", []))
        profile.interests = self._dedupe_list(by_field.get("interest", []))
        profile.recent_news = self._dedupe_list(
            by_field.get("recent_news", []), max_items=6
        )

        profile.all_sources = self._collect_all_sources(facts)

        logger.info(
            "synthesized profile for %r: %d career events, %d education, "
            "%d interests, %d news items, %d total sources",
            name, len(profile.career_timeline), len(profile.education),
            len(profile.interests), len(profile.recent_news),
            len(profile.all_sources),
        )
        return profile

    # ---- merging helpers -------------------------------------------------

    def _merge_single(self, facts: List[ExtractedFact], field_name: str = "") -> SourcedValue:
        if not facts:
            return not_available()

        is_same = self._same_money if field_name == "net_worth" else self._similar

        clusters: List[List[ExtractedFact]] = []
        for f in facts:
            placed = False
            for cluster in clusters:
                if is_same(f.value, cluster[0].value):
                    cluster.append(f)
                    placed = True
                    break
            if not placed:
                clusters.append([f])

        clusters.sort(key=lambda c: len(c), reverse=True)
        primary_cluster = clusters[0]
        primary_value = max(primary_cluster, key=lambda f: len(f.value)).value
        primary_sources = [f.source for f in primary_cluster]

        if len(clusters) == 1:
            confidence = Confidence.HIGH if len(primary_cluster) >= 2 else Confidence.MEDIUM
            conflicting = []
        else:
            confidence = Confidence.LOW
            conflicting = [
                SourcedValue(
                    value=max(c, key=lambda f: len(f.value)).value,
                    sources=[f.source for f in c],
                    confidence=(Confidence.HIGH if len(c) >= 2 else Confidence.MEDIUM),
                )
                for c in clusters[1:]
            ]
            logger.info(
                "conflict detected: %d distinct values found (primary=%r, "
                "alternates=%r)",
                len(clusters), primary_value, [c.value for c in conflicting],
            )

        return SourcedValue(
            value=primary_value,
            sources=primary_sources,
            confidence=confidence,
            conflicting_values=conflicting,
        )

    def _merge_longest(self, facts: List[ExtractedFact]) -> SourcedValue:
        """For biography: prefer the single richest snippet rather than
        voting, since biographies are prose, not discrete facts."""
        if not facts:
            return not_available()
        best = max(facts, key=lambda f: len(f.value))
        agreeing = [f for f in facts if self._similar(f.value, best.value)]
        confidence = Confidence.HIGH if len(agreeing) >= 2 else Confidence.MEDIUM
        return SourcedValue(
            value=best.value,
            sources=[f.source for f in facts][:4],
            confidence=confidence,
        )

    def _build_career_timeline(self, facts: List[ExtractedFact]) -> List[CareerEvent]:
        events: Dict[str, CareerEvent] = {}
        for f in facts:
            match = re.match(r"(\d{4})\s*[:\-]\s*(.+)", f.value)
            if match:
                year, desc = match.group(1), match.group(2).strip()
            else:
                year, desc = "n.d.", f.value
            key = f"{year}|{desc[:40].lower()}"
            if key in events:
                events[key].sources.append(f.source)
            else:
                events[key] = CareerEvent(year=year, description=desc, sources=[f.source])

        return sorted(
            events.values(),
            key=lambda e: (e.year == "n.d.", e.year),
        )

    def _dedupe_list(
        self, facts: List[ExtractedFact], max_items: int = 8
    ) -> List[SourcedValue]:
        clusters: List[List[ExtractedFact]] = []
        for f in facts:
            placed = False
            for cluster in clusters:
                if self._similar(f.value, cluster[0].value):
                    cluster.append(f)
                    placed = True
                    break
            if not placed:
                clusters.append([f])

        results = []
        for cluster in clusters[:max_items]:
            value = max(cluster, key=lambda f: len(f.value)).value
            confidence = Confidence.HIGH if len(cluster) >= 2 else Confidence.MEDIUM
            results.append(
                SourcedValue(
                    value=value,
                    sources=[f.source for f in cluster],
                    confidence=confidence,
                )
            )
        return results

    def _collect_all_sources(self, facts: List[ExtractedFact]) -> List[Source]:
        seen = {}
        for f in facts:
            seen[f.source.url] = f.source
        return list(seen.values())

    @staticmethod
    def _similar(a: str, b: str) -> bool:
        a_norm, b_norm = a.lower().strip(), b.lower().strip()
        if a_norm == b_norm:
            return True
        return SequenceMatcher(None, a_norm, b_norm).ratio() >= SIMILARITY_THRESHOLD

    _MONEY_RE = re.compile(
        r"\$?\s?([\d,.]+)\s*(billion|million|b|m)\b", re.IGNORECASE
    )

    @classmethod
    def _parse_money(cls, value: str):
        m = cls._MONEY_RE.search(value)
        if not m:
            return None
        amount = float(m.group(1).replace(",", ""))
        unit = m.group(2).lower()
        multiplier = 1_000_000_000 if unit.startswith("b") else 1_000_000
        return amount * multiplier

    @classmethod
    def _same_money(cls, a: str, b: str, tolerance: float = 0.15) -> bool:
        """Two monetary values are 'the same' only if within `tolerance`
        relative difference — a generic string similarity check is
        useless here since '$1.5 billion' and '$350 million' share most
        of their characters ('$', 'illion') despite being wildly
        different amounts."""
        va, vb = cls._parse_money(a), cls._parse_money(b)
        if va is None or vb is None:
            return cls._similar(a, b)
        if va == 0 or vb == 0:
            return va == vb
        relative_diff = abs(va - vb) / max(va, vb)
        return relative_diff <= tolerance
