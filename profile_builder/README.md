# Profile Builder

An AI-powered application that generates a structured public profile of a
named individual (e.g. an executive) from publicly available web
information, given just their **name** and a short **context** string
(e.g. `"CEO of Microsoft"`).

Built for the AI Engineer Intern take-home assignment. See
[`ARCHITECTURE.md`](./ARCHITECTURE.md) for the design rationale and how
conflict handling works.

## What it does

Given a name + context, the app:
1. Plans a set of targeted search queries covering biography, education,
   career, current role, net worth, recent news, and interests.
2. Searches the web (free, no API key) and fetches the top pages per query.
3. Extracts structured facts from each page, tagged with their source URL.
4. Merges facts across sources into one profile — surfacing **both**
   values (with sources) whenever sources disagree, and marking any field
   with no public data as `"Not publicly available"` instead of guessing.
5. Renders the result as JSON and as a readable Markdown report.

## Quick start

```bash
# 1. Clone and enter the repo
git clone <this-repo-url>
cd profile_builder

# 2. Install dependencies (all free/open-source, no paid keys required)
pip install -r requirements.txt

# 3. Run it
python main.py --name "Satya Nadella" --context "CEO of Microsoft"
```

Output is written to `output_files/<name_slug>.json`, `.md`, and `.html`,
and also printed to the console.

### The HTML dossier + PDF download

Alongside the JSON and Markdown output, every run also produces a styled,
standalone `<name_slug>.html` report matching the assignment's reference
infographic layout — open it directly in any browser (it opens
automatically after each run). It has a **Download PDF** button in the
top right that exports the page to PDF entirely client-side (via
`html2pdf.js`, loaded from a CDN), so no extra Python dependency or
server is needed.

A few details worth knowing:
- **Sources are hover tooltips, not visible lines.** Every fact has a
  small numbered "ⓘ" marker next to it — hover (or tab-focus) to see
  which URL(s) it came from, without cluttering the page. The full
  References section at the bottom still lists every source.
- **Color theme adapts to the person.** The page scans detected
  interests/industry and picks one of several palettes (Tech Blue,
  Finance Emerald, Creative Magenta, Science Violet, Sports Amber,
  Heritage Gold, or a default Classic Navy) — see `_pick_theme()` in
  `output/html_renderer.py`.
- **No automated photo lookup.** The pipeline does not search for or
  attach a photo of the person automatically — matching the correct
  photo to a name reliably (especially for common names) isn't solvable
  with simple web search, and there's no way to verify usage rights on a
  scraped image. Pass `--photo-url <url>` with a photo you've verified
  yourself if you want one included; otherwise a placeholder is shown.

See `output/html_renderer.py`.

### Useful flags

```bash
python main.py --name "..." --context "..." --verbose     # debug logging
python main.py --name "..." --context "..." --no-cache     # bypass cache
python main.py --name "..." --context "..." --output-dir ./my_output
```

### Try it on someone else

```bash
python main.py --name "Jensen Huang" --context "CEO of NVIDIA"
```

## LLM backend (pluggable, no paid API required)

The Extractor/Planner agents call a small `LLMClient` interface
(`tools/llm.py`) that auto-selects a backend at startup, in this order:

1. **Anthropic API** — used only if you set `ANTHROPIC_API_KEY` in your
   environment. Optional; not required to run the assignment.
2. **Ollama** (local, free) — used automatically if you have
   [Ollama](https://ollama.com) running locally (`ollama serve`) with a
   model pulled, e.g. `ollama pull llama3`. Set `OLLAMA_MODEL` to change
   the model (default `llama3`).
3. **HeuristicLLM** (default, zero-setup) — a regex/keyword-based
   extractor with no external dependency at all. This is what runs
   out-of-the-box with just `pip install -r requirements.txt`, so the
   assignment's "paid APIs are not required" constraint is satisfied by
   default, not just optionally.

Extraction quality with a real LLM (Ollama or Anthropic) is noticeably
higher than the heuristic fallback — the heuristic backend is intentionally
conservative (it omits a field rather than guessing) but has weaker recall.
The included `sample_output/` was generated with the heuristic backend
against real, live-researched source text so you can see its behavior
end-to-end without any model server.

## Project structure

```
profile_builder/
├── main.py                 # CLI entrypoint, orchestrates the pipeline
├── agents/
│   ├── planner.py           # generates targeted search queries
│   ├── retriever.py         # executes search + fetches/cleans pages
│   ├── extractor.py         # pulls structured facts from each page
│   └── synthesizer.py       # merges facts, handles conflicts, scores confidence
├── tools/
│   ├── search.py             # DuckDuckGo search wrapper (+ graceful fallback)
│   ├── scraper.py            # requests + trafilatura/BeautifulSoup extraction
│   ├── llm.py                 # pluggable LLM interface (Ollama/Anthropic/heuristic)
│   ├── cache.py               # SQLite cache (search results + page text)
│   └── logging_setup.py       # structured logging to logs/pipeline.log
├── schemas/
│   └── profile.py              # Profile / SourcedValue / Confidence dataclasses
├── output/
│   ├── renderer.py              # Markdown rendering
│   └── html_renderer.py          # HTML "dossier" rendering + PDF download button
├── sample_output/
│   ├── satya_nadella.json        # required sample output (JSON)
│   ├── satya_nadella.md          # required sample output (Markdown)
│   └── satya_nadella.html        # required sample output (HTML dossier + PDF export)
├── gen_sample.py                 # script used to (re)generate the sample output
├── requirements.txt
├── README.md
└── ARCHITECTURE.md
```

## Known limitations

- **HeuristicLLM quality**: the no-model fallback uses regex/keyword
  matching, not real language understanding. It can miss facts, pick a
  suboptimal "primary" value among several worded differently, or
  mis-segment sentences. It's designed to fail safe (omit rather than
  fabricate) but is not a substitute for a real LLM backend.
- **Search coverage**: DuckDuckGo's free search API can rate-limit or
  return thin results for very obscure individuals; the pipeline degrades
  gracefully (logs a warning, marks the relevant field
  "Not publicly available") rather than crashing.
- **Paywalled / JS-heavy pages**: some sites (e.g. certain news sites)
  block simple `requests` fetches or render content client-side; those
  pages are skipped rather than scraped incorrectly.
- **Net worth estimates**: figures from different trackers (SEC-filing-based
  insider-trade estimators, Forbes, Celebrity Net Worth, etc.) are
  frequently far apart because they use different methodologies (e.g. one
  share class vs. total wealth vs. compensation-derived estimates). The
  app surfaces this as a conflict rather than resolving it — resolving it
  correctly would require domain-specific financial modeling out of scope
  for this assignment.
- **No de-duplication across people with the same name**: the app assumes
  the `context` string is enough to disambiguate; it doesn't yet cross-check
  that every retrieved page is about the *same* person.
- **Not intended for surveillance or profiling private individuals.** This
  tool is built around publicly reported information about public/professional
  figures (the assignment's own example is a public company CEO) and should
  be used accordingly.
