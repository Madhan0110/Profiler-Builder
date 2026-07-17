"""
Extractor agent.

For each retrieved document, extract structured facts relevant to the
profile schema, tagging every fact with its source URL. Uses the
configured LLM backend when available (via a JSON-schema prompt); falls
back to the regex/keyword HeuristicLLM extractor otherwise so the
pipeline always produces *something* end to end without a model server.
"""
from __future__ import annotations

import logging
from typing import List

from agents.retriever import RetrievedDocument
from schemas.profile import ExtractedFact, Source
from tools.llm import LLMClient, HeuristicLLM

logger = logging.getLogger("profile_builder.extractor")

EXTRACTION_SYSTEM_PROMPT = """You are a careful research assistant extracting \
facts about a named individual from a single web page's text, for a public \
professional profile.

Rules:
- Only extract facts that are EXPLICITLY stated in the text. Never infer, \
guess, or fabricate.
- If the text is not actually about the target person, or contains no \
relevant facts, return an empty facts list.
- Output ONLY a JSON object of this exact shape, nothing else:
{"facts": [
  {"field": "<one of: nationality, current_role, industry, current_city, \
current_country, biography, education, career_event, interest, \
net_worth, recent_news, executive_summary>",
   "value": "<short factual string>",
   "year": "<year if field is career_event, else omit>"}
]}
- Keep each "value" concise (under 40 words).
- Prefer 0-6 high quality facts over many low quality ones.
"""


class ExtractorAgent:
    def __init__(self, llm: LLMClient):
        self.llm = llm

    def extract(
        self, documents: List[RetrievedDocument], person_name: str, context: str
    ) -> List[ExtractedFact]:
        all_facts: List[ExtractedFact] = []
        last_name = person_name.strip().split()[-1] if person_name.strip() else ""

        for doc in documents:
            if not self._is_relevant(doc, last_name):
                logger.info(
                    "skipping low-relevance document (too short or doesn't "
                    "mention %r): %s", person_name, doc.url,
                )
                continue
            try:
                if isinstance(self.llm, HeuristicLLM):
                    facts = self._extract_heuristic(doc, person_name)
                else:
                    facts = self._extract_llm(doc, person_name, context)
                all_facts.extend(facts)
            except Exception as e:
                # A single bad document should never take down extraction.
                logger.warning("extraction failed for %s: %s", doc.url, e)
                continue

        logger.info("extracted %d raw facts from %d documents",
                    len(all_facts), len(documents))
        return all_facts

    @staticmethod
    def _is_relevant(doc: RetrievedDocument, last_name: str, min_length: int = 150) -> bool:
        """Filter out pages that are too short to contain real content
        (blocked pages, 'please verify you're human' interstitials, etc.)
        or that never actually mention the person by name — both are
        common sources of noise/misattributed facts otherwise."""
        if len(doc.text) < min_length:
            return False
        if last_name and last_name.lower() not in doc.text.lower():
            return False
        return True

    def _extract_llm(
        self, doc: RetrievedDocument, person_name: str, context: str
    ) -> List[ExtractedFact]:
        user_prompt = (
            f"Target person: {person_name} ({context})\n"
            f"Source URL: {doc.url}\n"
            f"Page text:\n{doc.text[:6000]}"
        )
        result = self.llm.generate_json(EXTRACTION_SYSTEM_PROMPT, user_prompt)
        if not result or "facts" not in result:
            logger.debug("no structured facts parsed from %s", doc.url)
            return []

        source = Source(url=doc.url, title=doc.title)
        facts = []
        for f in result.get("facts", []):
            field = f.get("field")
            value = f.get("value")
            if not field or not value:
                continue
            if "year" in f and field == "career_event":
                value = f"{f['year']}: {value}"
            facts.append(
                ExtractedFact(
                    field_name=field, value=str(value).strip(),
                    source=source, raw_snippet=doc.text[:300],
                )
            )
        return facts

    def _extract_heuristic(
        self, doc: RetrievedDocument, person_name: str
    ) -> List[ExtractedFact]:
        assert isinstance(self.llm, HeuristicLLM)
        source = Source(url=doc.url, title=doc.title)
        raw = self.llm.extract_heuristic(doc.text, person_name=person_name)
        facts = []

        field_map = {
            "net_worth": "net_worth",
            "current_role": "current_role",
            "nationality": "nationality",
            "current_city": "current_city",
            "current_country": "current_country",
            "industry": "industry",
        }
        for raw_field, schema_field in field_map.items():
            if raw_field in raw:
                facts.append(
                    ExtractedFact(
                        field_name=schema_field, value=raw[raw_field],
                        source=source, raw_snippet=doc.text[:300],
                    )
                )

        if "summary_snippet" in raw and doc.target_field in (
            "biography", "basic_details"
        ):
            facts.append(
                ExtractedFact(
                    field_name="biography", value=raw["summary_snippet"],
                    source=source, raw_snippet=doc.text[:300],
                )
            )

        if doc.target_field == "recent_news" and "summary_snippet" in raw:
            facts.append(
                ExtractedFact(
                    field_name="recent_news", value=raw["summary_snippet"],
                    source=source, raw_snippet=doc.text[:300],
                )
            )

        if doc.target_field == "education":
            for sentence in raw.get("education_sentences", []):
                facts.append(
                    ExtractedFact(
                        field_name="education", value=sentence,
                        source=source, raw_snippet=doc.text[:300],
                    )
                )
            if not raw.get("education_sentences") and "summary_snippet" in raw:
                facts.append(
                    ExtractedFact(
                        field_name="education", value=raw["summary_snippet"],
                        source=source, raw_snippet=doc.text[:300],
                    )
                )

        if doc.target_field == "career_timeline":
            for ev in raw.get("career_events", []):
                facts.append(
                    ExtractedFact(
                        field_name="career_event",
                        value=f"{ev['year']}: {ev['text']}",
                        source=source, raw_snippet=doc.text[:300],
                    )
                )

        if doc.target_field == "interests":
            if "summary_snippet" in raw:
                facts.append(
                    ExtractedFact(
                        field_name="interest", value=raw["summary_snippet"],
                        source=source, raw_snippet=doc.text[:300],
                    )
                )

        return facts
