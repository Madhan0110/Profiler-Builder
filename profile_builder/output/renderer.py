"""Render a Profile object as human-readable Markdown."""
from __future__ import annotations

from schemas.profile import Profile, SourcedValue, Confidence


def _fmt_value(sv: SourcedValue) -> str:
    if sv.confidence == Confidence.NONE:
        return "_Not publicly available_"

    urls = ", ".join(f"[{i+1}]({s.url})" for i, s in enumerate(sv.sources)) or "no source"
    line = f"{sv.value} *(confidence: {sv.confidence.value}; sources: {urls})*"

    if sv.conflicting_values:
        line += "\n\n  **Conflicting reports found:**\n"
        for alt in sv.conflicting_values:
            alt_urls = ", ".join(f"[{i+1}]({s.url})" for i, s in enumerate(alt.sources)) or "no source"
            line += f"  - {alt.value} *(confidence: {alt.confidence.value}; sources: {alt_urls})*\n"
    return line


def render_markdown(profile: Profile) -> str:
    lines = []
    lines.append(f"# Profile: {profile.name}")
    lines.append(f"*Context: {profile.context}*")
    lines.append(f"*Generated: {profile.generated_at}*\n")

    lines.append("## Executive Summary")
    lines.append(_fmt_value(profile.executive_summary) + "\n")

    lines.append("## Basic Details")
    bd = profile.basic_details
    lines.append("| Field | Value |")
    lines.append("|---|---|")
    lines.append(f"| Full Name | {bd.full_name.value} |")
    lines.append(f"| Nationality | {_inline(bd.nationality)} |")
    lines.append(f"| Current Role/Occupation | {_inline(bd.current_role)} |")
    lines.append(f"| Industry | {_inline(bd.industry)} |")
    lines.append(f"| Current City | {_inline(bd.current_city)} |")
    lines.append(f"| Current Country | {_inline(bd.current_country)} |")
    lines.append("")

    lines.append("## Biography")
    lines.append(_fmt_value(profile.biography) + "\n")

    lines.append("## Career Timeline")
    if profile.career_timeline:
        for event in profile.career_timeline:
            srcs = ", ".join(f"[src]({s.url})" for s in event.sources)
            lines.append(f"- **{event.year}** — {event.description} {srcs}")
    else:
        lines.append("_Not publicly available_")
    lines.append("")

    lines.append("## Education")
    if profile.education:
        for e in profile.education:
            lines.append(f"- {_fmt_value(e)}")
    else:
        lines.append("_Not publicly available_")
    lines.append("")

    lines.append("## Interests")
    if profile.interests:
        for i in profile.interests:
            lines.append(f"- {_fmt_value(i)}")
    else:
        lines.append("_Not publicly available_")
    lines.append("")

    lines.append("## Estimated Net Worth")
    lines.append(_fmt_value(profile.estimated_net_worth) + "\n")

    lines.append("## Recent News / Public Activities")
    if profile.recent_news:
        for n in profile.recent_news:
            lines.append(f"- {_fmt_value(n)}")
    else:
        lines.append("_Not publicly available_")
    lines.append("")

    lines.append("## References & Source Links")
    for i, s in enumerate(profile.all_sources, start=1):
        title = s.title or s.url
        lines.append(f"{i}. [{title}]({s.url})")

    return "\n".join(lines)


def _inline(sv: SourcedValue) -> str:
    if sv.confidence == Confidence.NONE:
        return "Not publicly available"
    suffix = " ⚠️ conflicting reports" if sv.conflicting_values else ""
    return f"{sv.value} ({sv.confidence.value}){suffix}"
