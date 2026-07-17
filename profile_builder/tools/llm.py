"""
Pluggable LLM interface used by the Extractor and Synthesizer agents.

Design goal: the rest of the pipeline never talks to a specific model SDK.
It calls `llm.generate_json(system, user)` and gets a dict back. Swapping
models means changing `get_default_llm()` (or the --llm CLI flag) only.

Backends, in order of preference if nothing is configured:
  1. Ollama (local, free, no API key) — used if a local Ollama server is
     reachable at OLLAMA_HOST (default http://localhost:11434).
  2. Anthropic API — used only if ANTHROPIC_API_KEY is set in the
     environment (optional; assignment does not require a paid API).
  3. HeuristicLLM — a zero-dependency, regex/keyword-based extractor.
     This is the default fallback so the whole app runs out of the box
     with no model server and no API key, satisfying "paid APIs are not
     required." Quality is lower than a real LLM but the pipeline stays
     end-to-end functional.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Optional

logger = logging.getLogger("profile_builder.llm")


class LLMClient:
    name = "base"

    def generate_json(self, system: str, user: str) -> Optional[dict]:
        """Return a parsed JSON dict, or None on failure."""
        raise NotImplementedError


class OllamaLLM(LLMClient):
    name = "ollama"

    def __init__(self, model: str = "llama3", host: Optional[str] = None):
        self.model = model
        self.host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")

    def is_reachable(self) -> bool:
        try:
            import requests
            r = requests.get(f"{self.host}/api/tags", timeout=2)
            return r.status_code == 200
        except Exception:
            return False

    def generate_json(self, system: str, user: str) -> Optional[dict]:
        import requests
        try:
            resp = requests.post(
                f"{self.host}/api/generate",
                json={
                    "model": self.model,
                    "system": system,
                    "prompt": user,
                    "stream": False,
                    "format": "json",
                },
                timeout=60,
            )
            resp.raise_for_status()
            text = resp.json().get("response", "")
            return _safe_json_parse(text)
        except Exception as e:
            logger.warning("Ollama generation failed: %s", e)
            return None


class AnthropicLLM(LLMClient):
    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-4-6"):
        self.model = model

    def generate_json(self, system: str, user: str) -> Optional[dict]:
        try:
            import anthropic
            client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
            resp = client.messages.create(
                model=self.model,
                max_tokens=1500,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            text = "".join(
                block.text for block in resp.content if block.type == "text"
            )
            return _safe_json_parse(text)
        except Exception as e:
            logger.warning("Anthropic generation failed: %s", e)
            return None


class HeuristicLLM(LLMClient):
    """No-model, regex/keyword based fallback extractor.

    This exists so `python main.py ...` works immediately with zero setup.
    It is intentionally simple and conservative: it only returns a field
    if it finds a reasonably confident pattern match, otherwise it omits
    the field so the Synthesizer marks it 'Not publicly available' rather
    than guessing.
    """
    name = "heuristic"

    NET_WORTH_RE = re.compile(
        r"(?:net worth[^.$]{0,40}?)\$?\s?([\d,.]+)\s*(billion|million|B|M)\b",
        re.IGNORECASE,
    )
    YEAR_RE = re.compile(r"\b(18|19|20)\d{2}\b")
    # Deliberately NOT re.IGNORECASE: the org-name capture group relies on
    # [A-Z] to detect proper-noun word boundaries (e.g. stop at "company"),
    # so title case variants are spelled out explicitly instead.
    ROLE_RE = re.compile(
        r"\b(?<!Vice )(?<!vice )((?:[Cc]hairman and )?(?:[Cc]hief [Ee]xecutive "
        r"[Oo]fficer|CEO|[Cc]hairman|[Pp]resident|[Ff]ounder|[Cc]o-founder|"
        r"CTO|CFO|COO|[Mm]anaging [Dd]irector))(?:\s*\([^)]{1,15}\))?\s+"
        r"(?:of|at)\s+([A-Z][\w&,'\-]*(?:\s+[A-Z][\w&,'\-]*){0,3})"
    )
    EDUCATION_RE = re.compile(
        r"[^.]*\b(?:bachelor|master|m\.?s\.?|mba|ph\.?d|b\.?sc|degree|"
        r"university|institute of technology|college)\b[^.]*\.",
        re.IGNORECASE,
    )
    NATIONALITY_HINTS = [
        "American", "Indian", "British", "Canadian", "German", "French",
        "Chinese", "Japanese", "Indian-American", "Indian-born American",
    ]

    # "lives in Bellevue, Washington" / "based in London, UK" / "resides in ..."
    LOCATION_RE = re.compile(
        r"\b(?:lives?|resides?|based|headquartered)\s+in\s+"
        r"([A-Z][\w'\-]*(?:\s+[A-Z][\w'\-]*){0,2},\s*[A-Z][\w'\-]*(?:\s+[A-Z][\w'\-]*){0,2})",
    )
    US_STATES = {
        "washington", "california", "new york", "texas", "illinois",
        "massachusetts", "florida", "georgia", "colorado", "oregon",
        "virginia", "pennsylvania", "ohio", "michigan", "nevada",
    }
    INDUSTRY_KEYWORDS = [
        ("Technology", ["software", "cloud computing", "artificial intelligence",
                         "tech company", "technology company", "semiconductor"]),
        ("Finance", ["investment bank", "hedge fund", "asset management",
                     "financial services", "private equity"]),
        ("Healthcare", ["pharmaceutical", "biotech", "healthcare company", "medical device"]),
        ("Automotive", ["automaker", "automotive", "electric vehicle"]),
        ("Retail", ["retailer", "e-commerce", "retail company"]),
        ("Energy", ["oil and gas", "renewable energy", "energy company"]),
        ("Media & Entertainment", ["media company", "entertainment company", "streaming"]),
        ("Telecommunications", ["telecom", "telecommunications"]),
    ]

    def generate_json(self, system: str, user: str) -> Optional[dict]:
        # The Extractor agent, when using HeuristicLLM, calls
        # `extract_heuristic()` directly instead of this generic method.
        # This method still exists to satisfy the interface, and returns
        # a best-effort empty result if invoked directly.
        return {}

    def extract_heuristic(self, text: str, person_name: str = "") -> dict:
        facts = {}

        # Scope pattern matching to sentences that actually mention the
        # person (by last name). This is the fix for false positives like
        # picking up "Chinese" from an unrelated sentence about a
        # competitor elsewhere on the same page — without this, any
        # nationality/role/money mention anywhere on the page gets
        # attributed to the subject regardless of what it's actually
        # talking about.
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        last_name = person_name.strip().split()[-1] if person_name.strip() else ""
        if last_name:
            name_flags = [last_name.lower() in s.lower() for s in sentences]
            # Include a sentence if it names the person directly, OR the
            # immediately preceding sentence did (handles pronoun
            # continuations like "Satya Nadella is CEO... He is American
            # and lives in Bellevue.") — but NOT sentences two or more
            # away, so an unrelated paragraph later on the same page
            # (e.g. about a competitor) doesn't get attributed to them.
            relevant = [
                s for i, s in enumerate(sentences)
                if name_flags[i] or (i > 0 and name_flags[i - 1])
            ]
            relevant_text = " ".join(relevant) if relevant else ""
        else:
            relevant = sentences
            relevant_text = text

        if not relevant_text:
            # Page doesn't actually mention the person by name anywhere —
            # too unreliable to extract anything from.
            return facts

        m = self.NET_WORTH_RE.search(relevant_text) or self.NET_WORTH_RE.search(text)
        if m:
            facts["net_worth"] = f"${m.group(1)} {m.group(2)}"

        role_matches = list(self.ROLE_RE.finditer(relevant_text))
        preferred = [
            m for m in role_matches
            if "ceo" in m.group(1).lower() or "chief executive" in m.group(1).lower()
            or "chairman" in m.group(1).lower()
        ]
        chosen = (preferred or role_matches)
        if chosen:
            m = chosen[0]
            title, org = m.group(1).strip(), m.group(2).strip(" ,.")
            facts["current_role"] = f"{title} of {org}"

        for nat in self.NATIONALITY_HINTS:
            if re.search(rf"\b{re.escape(nat)}\b", relevant_text):
                facts["nationality"] = nat
                break

        loc_match = self.LOCATION_RE.search(relevant_text)
        if loc_match:
            location = loc_match.group(1).strip()
            facts["location_raw"] = location
            # last comma-separated segment is city; the piece after the
            # comma is treated as state/country
            parts = [p.strip() for p in location.split(",")]
            if len(parts) >= 2:
                facts["current_city"] = parts[0]
                region = parts[-1]
                if region.lower() in self.US_STATES:
                    facts["current_country"] = "United States"
                else:
                    facts["current_country"] = region

        for industry_label, keywords in self.INDUSTRY_KEYWORDS:
            if any(kw in relevant_text.lower() or kw in text.lower() for kw in keywords):
                facts["industry"] = industry_label
                break

        years = re.findall(r"\b(?:18|19|20)\d{2}\b", relevant_text)
        if years:
            facts["mentioned_years"] = sorted(set(years))

        edu_matches = self.EDUCATION_RE.finditer(relevant_text)
        education = [m.group(0).strip() for m in edu_matches]
        if education:
            facts["education_sentences"] = education[:3]

        # sentences mentioning a year -> candidate career events
        career_events = []
        for s in relevant:
            year_match = re.search(r"\b((?:18|19|20)\d{2})\b", s)
            if year_match and len(s) < 220:
                career_events.append({"year": year_match.group(1), "text": s.strip()})
        if career_events:
            facts["career_events"] = career_events[:5]

        if relevant:
            facts["summary_snippet"] = " ".join(relevant[:3])[:600]

        return facts


def get_default_llm() -> LLMClient:
    """Pick the best available backend, degrading gracefully."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        logger.info("Using AnthropicLLM backend")
        return AnthropicLLM()

    ollama = OllamaLLM(model=os.environ.get("OLLAMA_MODEL", "llama3"))
    if ollama.is_reachable():
        logger.info("Using OllamaLLM backend (%s)", ollama.model)
        return ollama

    logger.info("No LLM backend reachable; using HeuristicLLM (no-model fallback)")
    return HeuristicLLM()


def _safe_json_parse(text: str) -> Optional[dict]:
    text = text.strip()
    text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                pass
        logger.warning("Could not parse JSON from LLM output: %.200s", text)
        return None
