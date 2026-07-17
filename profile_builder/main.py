#!/usr/bin/env python3
"""
Profile Builder — CLI entrypoint.

Usage:
    python main.py --name "Satya Nadella" --context "CEO of Microsoft"

Orchestrates: Planner -> Retriever -> Extractor -> Synthesizer -> Renderer.
Each stage is a separate, independently testable class (see agents/).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
import webbrowser
from pathlib import Path

from agents.extractor import ExtractorAgent
from agents.planner import PlannerAgent
from agents.retriever import RetrieverAgent
from agents.synthesizer import SynthesizerAgent
from output.html_renderer import render_html
from output.renderer import render_markdown
from tools.cache import Cache
from tools.llm import get_default_llm
from tools.logging_setup import setup_logging
from tools.search import get_default_search_tool

logger = logging.getLogger("profile_builder.main")

OUTPUT_DIR = Path(__file__).resolve().parent / "output_files"


def slugify(name: str) -> str:
    return "_".join(name.lower().split())


def run_pipeline(name: str, context: str, no_cache: bool = False) -> dict:
    t0 = time.time()
    logger.info("=== Starting pipeline for name=%r context=%r ===", name, context)

    cache = Cache()
    if no_cache:
        cache.clear_all()
        logger.info("cache cleared (--no-cache)")

    llm = get_default_llm()
    search_tool = get_default_search_tool()

    planner = PlannerAgent(llm)
    retriever = RetrieverAgent(search_tool, cache)
    extractor = ExtractorAgent(llm)
    synthesizer = SynthesizerAgent()

    queries = planner.plan(name, context)
    documents = retriever.retrieve(queries)

    if not documents:
        logger.error(
            "No documents retrieved for %r — check network/search backend. "
            "Producing an empty-but-valid profile instead of crashing.", name
        )

    facts = extractor.extract(documents, name, context)
    profile = synthesizer.synthesize(facts, name, context)

    elapsed = time.time() - t0
    logger.info("=== Pipeline complete in %.1fs (llm=%s, search=%s) ===",
                elapsed, llm.name, type(search_tool).__name__)

    return profile.to_dict(), profile


def main():
    parser = argparse.ArgumentParser(description="AI-Powered Profile Builder")
    parser.add_argument("--name", required=True, help="Full name of the person")
    parser.add_argument("--context", required=True, help="Short context, e.g. 'CEO of Microsoft'")
    parser.add_argument("--no-cache", action="store_true", help="Bypass cache and re-fetch everything")
    parser.add_argument("--verbose", action="store_true", help="Enable debug logging")
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR), help="Where to write JSON/MD/HTML output")
    parser.add_argument("--no-browser", action="store_true", help="Don't auto-open the HTML report in a browser")
    parser.add_argument("--photo-url", default="", help="Optional URL to a photo of the person (not auto-fetched)")
    args = parser.parse_args()

    setup_logging(verbose=args.verbose)

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    profile_dict, profile = run_pipeline(args.name, args.context, no_cache=args.no_cache)

    slug = slugify(args.name)
    json_path = out_dir / f"{slug}.json"
    md_path = out_dir / f"{slug}.md"
    html_path = out_dir / f"{slug}.html"

    json_path.write_text(json.dumps(profile_dict, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(profile), encoding="utf-8")
    html_path.write_text(render_html(profile, photo_url=args.photo_url), encoding="utf-8")

    print(f"\nProfile written to:\n  {json_path}\n  {md_path}\n  {html_path}\n")
    print(render_markdown(profile))

    if not args.no_browser:
        webbrowser.open(html_path.resolve().as_uri())


if __name__ == "__main__":
    sys.exit(main())
