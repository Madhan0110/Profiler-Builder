# Architecture

## Overview

The pipeline is a **four-stage agent chain**, each stage a separate,
independently testable class, rather than one giant prompt to an LLM:

```
 name + context
      │
      ▼
 ┌───────────┐    queries    ┌─────────────┐   documents   ┌────────────┐   facts   ┌──────────────┐
 │  Planner  │ ───────────▶  │  Retriever  │ ────────────▶ │  Extractor │ ────────▶ │ Synthesizer  │ ──▶ Profile
 └───────────┘               └─────────────┘               └────────────┘           └──────────────┘
                                    │                                                       │
                              (search + scrape,                                    (merge, detect
                               cached in SQLite)                                    conflicts, score
                                                                                     confidence)
```

1. **Planner** (`agents/planner.py`) — turns `(name, context)` into 7-9
   targeted search queries, one per profile section (biography, education,
   career, current role, net worth, recent news, interests). The query
   templates are deterministic so schema coverage is guaranteed by
   construction; if an LLM backend is available, the planner asks it for
   1-2 *additional* creative queries on top of the template set.

2. **Retriever** (`agents/retriever.py`) — executes each query via a free
   search tool (DuckDuckGo, `tools/search.py`), then fetches and extracts
   clean text from the top results per query (`tools/scraper.py`, using
   `trafilatura` with a BeautifulSoup fallback). Both search results and
   page text are cached in SQLite (`tools/cache.py`) so re-running the
   same person is fast and doesn't re-hit the network. Every failure
   (timeout, empty result, unparseable page) is logged and skipped.

3. **Extractor** (`agents/extractor.py`) — for every retrieved document,
   pulls out structured facts relevant to the profile schema and tags
   each fact with the source URL it came from. Uses the pluggable
   `LLMClient` (`tools/llm.py`) for a JSON-schema extraction prompt when a
   real model is available, or a conservative regex/keyword extractor
   (`HeuristicLLM`) when it isn't — see "Why multi-step, not a single
   prompt" below.

4. **Synthesizer** (`agents/synthesizer.py`) — merges the raw fact list
   into the final `Profile` object. This is the conflict-handling and
   confidence-scoring stage (details below).

`output/renderer.py` then turns the `Profile` into readable Markdown; the
raw dataclasses (`schemas/profile.py`) already serialize cleanly to JSON.

## Why a multi-step pipeline instead of one LLM prompt

A single "here's a name, write me a profile" prompt would:
- Hallucinate facts with no way to distinguish real data from invented data.
- Provide no per-fact source attribution (the assignment explicitly
  requires "References and Source Links" and fact-level provenance).
- Have no mechanism to notice when two sources disagree — it would just
  silently pick one number.
- Be impossible to test in parts — you can't unit-test "did the model
  hallucinate" the way you can unit-test "did the Retriever correctly
  cache a search result" or "did the Synthesizer correctly detect a
  net-worth conflict."

Splitting search, extraction, and synthesis into separate stages means
every fact in the final profile can be traced back to: which query found
it → which page it came from → which extraction pass pulled it out →
how it was merged/scored. That traceability is what makes "Missing or
conflicting information should be clearly identified instead of being
guessed or fabricated" actually enforceable rather than just a prompt
instruction an LLM might ignore.

## How conflict handling works

Every fact extracted from a page becomes an `ExtractedFact(field_name,
value, source)`. The Synthesizer groups same-field facts into clusters of
"the same value" using two strategies:

- **Text fields** (nationality, current role, biography, education,
  interests): clustered using `difflib.SequenceMatcher` string similarity
  (threshold 0.55). Values above the threshold are treated as re-statements
  of the same fact from different sources; values below it are treated as
  genuinely different claims.

- **Monetary fields** (net worth): clustered using a **numeric-aware**
  comparator instead of string similarity. This matters because
  `"$1.5 billion"` and `"$350 million"` are ~75% similar as raw strings
  (they share `"$"`, `" "`, and `"illion"`), which would wrongly merge two
  wildly different dollar amounts into one cluster. Instead, monetary
  values are parsed to a float and clustered only if they're within 15%
  relative difference of each other.

Once clustered:
- The **largest cluster** (most sources agreeing) becomes the primary
  value.
- **Every other cluster** is attached as a `conflicting_value`, each with
  its own sources — so the final profile shows, e.g., a primary net-worth
  figure *and* two alternate estimates with their own citations, instead
  of silently picking a winner.
- **Confidence** is then: `High` if the primary cluster has 2+ independent
  sources and no conflicting clusters exist; `Medium` if only 1 source (or
  it's the primary but conflicts exist and it's a plausible value);
  `Low/Unverified` if the field has any conflicting cluster; `Not publicly
  available` if no facts were found for that field at all (never
  fabricated).

## Why free/pluggable tooling

- **Search**: DuckDuckGo via `duckduckgo-search`/`ddgs` — no API key.
- **Scraping**: `requests` + `trafilatura` (boilerplate-free text
  extraction) with a `BeautifulSoup` fallback if trafilatura isn't
  installed or fails on a page.
- **LLM**: abstracted behind `tools.llm.LLMClient` so the model is
  swappable without touching any agent code. Auto-detects, in order:
  Anthropic API (only if `ANTHROPIC_API_KEY` is set) → local Ollama (if
  reachable) → `HeuristicLLM`, a zero-dependency regex/keyword extractor
  that keeps the whole pipeline runnable with literally nothing installed
  beyond `pip install -r requirements.txt`. This directly satisfies "Paid
  APIs are not required" as a default, not just an option.

## Engineering quality choices

- **Caching** (`tools/cache.py`): SQLite, namespaced by pipeline stage
  (`search:<query hash>`, `page:<url hash>`), with a 1-week TTL. Re-running
  the same person is near-instant and doesn't re-hit external sites.
- **Structured logging** (`tools/logging_setup.py`): every stage logs to
  both console and `logs/pipeline.log` — what was searched, how many
  results came back, which pages were fetched/skipped and why, how many
  facts were extracted, and every conflict detected during synthesis.
- **Error handling**: search failures retry with backoff then degrade to
  an empty result set; page fetch failures (timeout, 4xx/5xx, unparseable
  HTML) are caught per-page and logged, never crash the run; a single bad
  document during extraction is caught and skipped without losing the
  rest of the pipeline's work.
- **Confidence indicator**: every `SourcedValue` in the schema carries a
  `Confidence` enum (`High` / `Medium` / `Low/Unverified` / `Not publicly
  available`), rendered inline in both JSON and Markdown output.
- **Modularity**: each agent is a small class with one constructor
  dependency (the tool/LLM it needs) and one public method, so each can be
  unit-tested with fake inputs (see the pattern used in `gen_sample.py`,
  which drives `ExtractorAgent`/`SynthesizerAgent` directly with synthetic
  `RetrievedDocument` objects).
