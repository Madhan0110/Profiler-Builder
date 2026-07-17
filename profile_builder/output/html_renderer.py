"""
HTML profile renderer, styled to match the reference infographic layout
from the assignment brief (light card, navy header, icon-badge section
headers, a basic-details table, a dotted career timeline, and three
colored footer boxes for net worth / recent news / references).

Pure function of the Profile schema — works for any person the pipeline
generates. Includes a client-side "Download PDF" button (html2pdf.js from
a CDN, no extra Python dependency).
"""
from __future__ import annotations

import math
from html import escape
from typing import List
from urllib.parse import urlparse

from schemas.profile import Confidence, Profile, Source, SourcedValue
from agents.synthesizer import SynthesizerAgent


def _domain(url: str) -> str:
    try:
        netloc = urlparse(url).netloc
        return netloc.replace("www.", "") or url
    except Exception:
        return url


def _na(sv: SourcedValue) -> bool:
    return sv.confidence == Confidence.NONE


def _val(sv: SourcedValue) -> str:
    return "Not publicly available" if _na(sv) else sv.value


def _conf_tag(sv: SourcedValue) -> str:
    if _na(sv):
        return ""
    label = {"High": "high", "Medium": "med", "Low/Unverified": "low"}.get(sv.confidence.value, "med")
    text = "Verified (2+ sources)" if label == "high" else ("Single source" if label == "med" else "Conflicting sources")
    return f'<span class="tag {label}">{escape(text)}</span>'


def _source_tag(sources: List[Source]) -> str:
    """A small 'ⓘ' marker that reveals sources in a hover tooltip instead
    of printing a visible 'Source: ...' line under every fact — keeps the
    page dense/single-page while still keeping every fact traceable."""
    if not sources:
        return ""
    n = len(sources)
    tip_links = "".join(
        f'<a href="{escape(s.url)}" target="_blank" rel="noopener">{escape(_domain(s.url))}</a>'
        for s in sources
    )
    badge = f"{n}" if n > 1 else "i"
    return (
        f'<span class="src-tag" tabindex="0">'
        f'<span class="src-badge">{badge}</span>'
        f'<span class="src-tip">{tip_links}</span>'
        f'</span>'
    )


def _icon(name: str) -> str:
    icons = {
        "user": '<circle cx="12" cy="8" r="3.4"/><path d="M5 20c0-3.9 3.1-7 7-7s7 3.1 7 7"/>',
        "id": '<rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="8.5" cy="12" r="2"/><path d="M13 10h6M13 14h6M5.5 17c.5-1.6 1.7-2.5 3-2.5s2.5.9 3 2.5"/>',
        "book": '<path d="M4 5.5C4 4.7 4.7 4 5.5 4H12v16H5.5A1.5 1.5 0 0 1 4 18.5v-13Z"/><path d="M20 5.5c0-.8-.7-1.5-1.5-1.5H12v16h6.5a1.5 1.5 0 0 0 1.5-1.5v-13Z"/>',
        "chart": '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
        "cap": '<path d="M12 3 2 8l10 5 10-5-10-5Z"/><path d="M6 10.5V16c0 1.5 2.7 3 6 3s6-1.5 6-3v-5.5"/>',
        "heart": '<path d="M12 20.5S3.5 15 3.5 9a4.7 4.7 0 0 1 8.5-2.7A4.7 4.7 0 0 1 20.5 9c0 6-8.5 11.5-8.5 11.5Z"/>',
        "dollar": '<circle cx="12" cy="12" r="9"/><path d="M12 6.5v11M15 9.2c0-1.2-1.3-2.2-3-2.2s-3 1-3 2.2 1.3 1.8 3 2 3 .8 3 2-1.3 2.2-3 2.2-3-1-3-2.2"/>',
        "news": '<rect x="3" y="4.5" width="15" height="15" rx="1.5"/><path d="M18 8.5h3v9a2 2 0 0 1-2 2H8"/><path d="M6.5 8h8M6.5 11h8M6.5 14h5"/>',
        "link": '<path d="M9.5 14.5 14.5 9.5"/><path d="M11 7l1.6-1.6a3.5 3.5 0 0 1 5 5L16 12"/><path d="M13 17l-1.6 1.6a3.5 3.5 0 0 1-5-5L8 12"/>',
    }
    return (
        f'<span class="icon-badge"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{icons.get(name, "")}</svg></span>'
    )


def _section_header(icon: str, title: str) -> str:
    return f'<div class="sec-head">{_icon(icon)}<h2>{escape(title)}</h2></div>'


def _career_timeline_html(profile: Profile) -> str:
    if not profile.career_timeline:
        return '<p class="muted-note">Not publicly available.</p>'
    rows = []
    for ev in profile.career_timeline:
        rows.append(
            f'<div class="tl-row">'
            f'<span class="tl-dot"></span>'
            f'<span class="tl-year">{escape(ev.year)}</span>'
            f'<span class="tl-desc">{escape(ev.description)}{_source_tag(ev.sources)}</span>'
            f'</div>'
        )
    return f'<div class="timeline">{"".join(rows)}</div>'


def _bullet_list_html(items: List[SourcedValue], two_col: bool = False) -> str:
    if not items:
        return '<p class="muted-note">Not publicly available.</p>'
    lis = []
    for item in items:
        lis.append(
            f'<li>{escape(item.value)} {_conf_tag(item)}{_source_tag(item.sources)}</li>'
        )
    cls = "bullets two-col" if two_col else "bullets"
    return f'<ul class="{cls}">{"".join(lis)}</ul>'


def _net_worth_html(sv: SourcedValue) -> str:
    if _na(sv):
        return '<div class="nw-figure">Not publicly available</div>'

    if not sv.conflicting_values:
        return (
            f'<div class="nw-figure">{escape(sv.value)}{_source_tag(sv.sources)}</div>'
            f'<div class="nw-note">{_conf_tag(sv)}</div>'
        )

    all_vals = [sv] + sv.conflicting_values
    parsed = [(SynthesizerAgent._parse_money(v.value), v) for v in all_vals]
    parsed = [(a, v) for a, v in parsed if a]

    if len(parsed) >= 2:
        lo_v = min(all_vals, key=lambda v: SynthesizerAgent._parse_money(v.value) or 0)
        hi_v = max(all_vals, key=lambda v: SynthesizerAgent._parse_money(v.value) or 0)
        headline = f"{escape(lo_v.value)} &ndash; {escape(hi_v.value)}"
    else:
        headline = escape(sv.value)

    alt_lines = "".join(
        f'<li>{escape(v.value)}{_source_tag(v.sources)}</li>' for v in all_vals
    )
    return (
        f'<div class="nw-figure">{headline}</div>'
        f'<div class="nw-note">Reports conflict across {len(all_vals)} sources — shown, not resolved:</div>'
        f'<ul class="nw-alts">{alt_lines}</ul>'
    )


def _news_html(items: List[SourcedValue]) -> str:
    if not items:
        return '<p class="muted-note">Not publicly available.</p>'
    lis = "".join(f'<li>{escape(i.value)}{_source_tag(i.sources)}</li>' for i in items)
    return f'<ul class="bullets tight">{lis}</ul>'


def _references_html(sources: List[Source]) -> str:
    if not sources:
        return '<p class="muted-note">No sources recorded.</p>'
    lis = "".join(
        f'<li><a href="{escape(s.url)}" target="_blank" rel="noopener">{escape(s.title or _domain(s.url))}</a></li>'
        for s in sources
    )
    return f'<ul class="bullets tight">{lis}</ul>'


def _basic_details_row(profile: Profile) -> str:
    bd = profile.basic_details
    fields = [
        ("Full Name", bd.full_name),
        ("Nationality", bd.nationality),
        ("Current Role / Occupation", bd.current_role),
        ("Industry", bd.industry),
        ("Current City", bd.current_city),
        ("Current Country", bd.current_country),
    ]
    heads = "".join(f"<th>{escape(label)}</th>" for label, _ in fields)
    cells = "".join(
        f'<td>{escape(_val(sv))}{_source_tag(sv.sources)}'
        f'{"" if _na(sv) else "<br>" + _conf_tag(sv)}</td>'
        for _, sv in fields
    )
    return f'<table class="details-table"><thead><tr>{heads}</tr></thead><tbody><tr>{cells}</tr></tbody></table>'


# ---------------------------------------------------------------------
# Theming: pick a color palette based on the person's detected interests
# and industry, so the page doesn't look identical for every profile.
# ---------------------------------------------------------------------
_THEMES = {
    "technology":   {"primary": "#1d4ed8", "primary_dark": "#1e3a8a", "label": "Tech Blue"},
    "finance":      {"primary": "#065f46", "primary_dark": "#053f31", "label": "Finance Emerald"},
    "creative":     {"primary": "#9d174d", "primary_dark": "#701038", "label": "Creative Magenta"},
    "science":      {"primary": "#5b21b6", "primary_dark": "#3f1583", "label": "Science Violet"},
    "sports":       {"primary": "#c2410c", "primary_dark": "#8a2d08", "label": "Sports Amber"},
    "philanthropy": {"primary": "#92400e", "primary_dark": "#6b2f0a", "label": "Heritage Gold"},
    "default":      {"primary": "#14315e", "primary_dark": "#0b1e3f", "label": "Classic Navy"},
}
_THEME_KEYWORDS = {
    "technology":   ["technology", "artificial intelligence", " ai ", "software", "cloud",
                      "engineering", "computer", "semiconductor"],
    "finance":      ["finance", "investment", "banking", "economics", "hedge fund",
                      "private equity", "financial"],
    "creative":     ["art", "music", "design", "film", "fashion", "photography",
                      "writing", "poetry", "media", "entertainment"],
    "science":      ["science", "research", "medicine", "biology", "physics",
                      "chemistry", "space", "healthcare"],
    "sports":       ["sports", "cricket", "football", "basketball", "tennis",
                      "golf", "athletics", "soccer"],
    "philanthropy": ["philanthropy", "humanitarian", "charity", "nonprofit",
                      "education reform", "policy"],
}


def _pick_theme(profile: Profile) -> dict:
    text_bits = [i.value for i in profile.interests]
    if not _na(profile.basic_details.industry):
        text_bits.append(profile.basic_details.industry.value)
    corpus = f" {' '.join(text_bits).lower()} "

    for theme_key, keywords in _THEME_KEYWORDS.items():
        if any(kw in corpus for kw in keywords):
            return _THEMES[theme_key]
    return _THEMES["default"]


_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Profile: {name}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<script src="https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js"></script>
<style>
{css}
</style>
</head>
<body>

<div class="toolbar">
  <button class="btn-download" id="downloadBtn">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
    Download PDF
  </button>
</div>

<div class="wrap">
<div class="card" id="dossier">

  <h1>PROFILE: {name_upper}</h1>
  <div class="title-rule"></div>

  <div class="top-row">
    <div class="photo-box">{photo_box_inner}</div>
    <div class="exec-summary">
      {sec_head_exec}
      <p>{exec_summary}</p>
    </div>
  </div>

  <hr class="div">

  {sec_head_basic}
  {basic_details_table}

  <hr class="div">

  {sec_head_bio}
  <p>{biography}</p>

  <hr class="div">

  <div class="two-col">
    <div>
      {sec_head_career}
      {career_timeline}
    </div>
    <div>
      {sec_head_education}
      {education}
      <div style="height:18px;"></div>
      {sec_head_interests}
      {interests}
    </div>
  </div>

  <hr class="div">

  <div class="footer-row">
    <div class="fbox green">
      {sec_head_networth}
      {net_worth}
    </div>
    <div class="fbox yellow">
      {sec_head_news}
      {recent_news}
    </div>
    <div class="fbox blue">
      {sec_head_refs}
      {references}
    </div>
  </div>

  <p class="footnote">Note: information compiled from publicly available sources as of {generated} and is subject to change.</p>

</div>
</div>

<script>
  document.getElementById('downloadBtn').addEventListener('click', function(){{
    const btn = this;
    const toolbar = document.querySelector('.toolbar');
    const original = btn.innerHTML;
    btn.innerHTML = 'Preparing…';
    toolbar.style.visibility = 'hidden';

    const el = document.getElementById('dossier');
    const opt = {{
      margin: [8, 8, 10, 8],
      filename: '{filename}',
      image: {{ type: 'jpeg', quality: 0.98 }},
      html2canvas: {{ scale: 2, backgroundColor: '#ffffff', useCORS: true }},
      jsPDF: {{ unit: 'mm', format: 'a4', orientation: 'portrait' }},
      pagebreak: {{ mode: ['css', 'legacy'] }}
    }};

    html2pdf().set(opt).from(el).save().then(() => {{
      toolbar.style.visibility = 'visible';
      btn.innerHTML = original;
    }}).catch(() => {{
      toolbar.style.visibility = 'visible';
      btn.innerHTML = original;
    }});
  }});
</script>

</body>
</html>
"""

_CSS = """
  :root{
    --navy: #14315e; --navy-dark: #0b1e3f; --blue: #2f5fa8;
    --ink: #23272f; --muted: #6b7280; --line: #d7dce3; --table-line: #e6e9ee;
    --green-bg: #eef8ee; --green-border: #bfe3bf; --green-text: #2f7d32;
    --yellow-bg: #fffaea; --yellow-border: #f0dfa0; --yellow-text: #8a6d1d;
    --blue-bg: #eaf1fb; --blue-border: #c3d8f0; --sans: 'Inter', sans-serif;
  }
  *{ box-sizing: border-box; }
  html, body{ margin:0; padding:0; background:#f4f5f7; }
  body{ font-family: var(--sans); color: var(--ink); line-height: 1.5; }
  .toolbar{ position: sticky; top:0; z-index:50; display:flex; justify-content:center; padding:16px; background:#f4f5f7; }
  .btn-download{ font-family: var(--sans); font-weight:600; font-size:13px; color:#fff; background: var(--navy);
                 border:none; padding:11px 20px; border-radius:6px; cursor:pointer; display:flex; align-items:center; gap:8px;
                 box-shadow: 0 2px 6px rgba(20,49,94,0.25); transition: background .15s ease, transform .15s ease; }
  .btn-download:hover{ background: var(--navy-dark); transform: translateY(-1px); }
  .btn-download svg{ width:14px; height:14px; }
  .wrap{ max-width: 980px; margin: 0 auto; padding: 0 16px 60px; }
  .card{ background:#fff; border: 2px solid var(--navy); border-radius: 10px; padding: 34px 40px 26px; }
  h1{ font-size: 30px; font-weight: 800; color: var(--navy); text-align:center; letter-spacing:0.02em; margin: 4px 0 14px; }
  .title-rule{ height:3px; background: var(--navy); margin-bottom: 26px; border-radius:2px; }
  hr.div{ border:none; border-top:1px solid var(--line); margin: 22px 0; }
  .top-row{ display:flex; gap: 30px; align-items:flex-start; }
  .photo-box{ width:150px; height:170px; flex-shrink:0; border:1px dashed #b9c2cf; border-radius:8px; background:#f7f8fa;
              display:flex; flex-direction:column; align-items:center; justify-content:center; gap:10px; color:#9aa4b2; text-align:center; padding:10px; }
  .photo-box svg{ width:44px; height:44px; }
  .photo-box span{ font-size:11px; line-height:1.4; }
  .exec-summary{ flex:1; }
  .sec-head{ display:flex; align-items:center; gap:10px; margin-bottom: 10px; }
  .sec-head h2{ font-size:15px; font-weight:800; color: var(--navy); letter-spacing:0.03em; margin:0; text-transform:uppercase; }
  .icon-badge{ width:30px; height:30px; border-radius:50%; border:2px solid var(--blue); color: var(--blue);
               display:flex; align-items:center; justify-content:center; flex-shrink:0; }
  .icon-badge svg{ width:16px; height:16px; }
  p{ font-size: 14.5px; margin: 0 0 6px; }
  .details-table{ width:100%; border-collapse: collapse; }
  .details-table th, .details-table td{ border:1px solid var(--table-line); padding:10px 12px; text-align:center;
                                          font-size:13px; vertical-align: top; }
  .details-table th{ background:#f7f9fc; color: var(--navy); font-weight:700; font-size:12px; }
  .details-table td{ font-weight:500; }
  .two-col{ display:grid; grid-template-columns: 1fr 1fr; gap: 40px; }
  @media (max-width: 680px){ .two-col{ grid-template-columns: 1fr; } .top-row{ flex-direction:column; } }
  .timeline{ padding-left: 4px; }
  .tl-row{ display:grid; grid-template-columns: 14px 90px 1fr; gap: 12px; align-items:start; margin-bottom: 12px; position:relative; }
  .tl-dot{ width:9px; height:9px; border-radius:50%; background: var(--navy); margin-top:5px; }
  .tl-year{ font-weight:700; color: var(--navy); font-size:13px; white-space:nowrap; }
  .tl-desc{ font-size:13.5px; }
  .bullets{ margin:0; padding-left: 18px; font-size:13.5px; }
  .bullets li{ margin-bottom: 8px; }
  .bullets.two-col{ columns: 2; column-gap: 24px; }
  .bullets.tight li{ margin-bottom:10px; }
  .tag{ display:inline-block; font-size:10px; font-weight:700; letter-spacing:0.03em; text-transform:uppercase;
        padding:1px 7px; border-radius:10px; margin-left:4px; }
  .tag.high{ color:#2f7d32; background:#eaf6ea; border:1px solid #bfe3bf; }
  .tag.med{ color:#6b7280; background:#f2f3f5; border:1px solid #dfe2e7; }
  .tag.low{ color:#b45309; background:#fff3e0; border:1px solid #f0d9a0; }
  .srcline{ font-size:11px; color: var(--muted); margin-top:2px; }
  .srcline a{ color: var(--blue); text-decoration:none; }
  .srcline a:hover{ text-decoration:underline; }
  .src-tag{ position:relative; display:inline-block; margin-left:4px; outline:none; }
  .src-badge{ display:inline-flex; align-items:center; justify-content:center; width:14px; height:14px;
              border-radius:50%; background:#eef1f5; color: var(--muted); font-size:9px; font-weight:700;
              cursor:help; border:1px solid var(--line); vertical-align: 1px; }
  .src-badge:hover{ background: var(--navy); color:#fff; border-color: var(--navy); }
  .src-tip{ display:none; position:absolute; bottom:135%; left:50%; transform:translateX(-50%);
            background:#1f2530; color:#fff; padding:7px 10px; border-radius:6px; font-size:11px;
            white-space:nowrap; z-index:30; box-shadow:0 6px 18px rgba(0,0,0,0.28); }
  .src-tip::after{ content:""; position:absolute; top:100%; left:50%; transform:translateX(-50%);
                    border:5px solid transparent; border-top-color:#1f2530; }
  .src-tip a{ display:block; color:#9fc4ff; text-decoration:none; padding:1px 0; }
  .src-tip a:hover{ text-decoration:underline; }
  .src-tag:hover .src-tip, .src-tag:focus .src-tip{ display:block; }
  .photo-box img{ width:100%; height:100%; object-fit:cover; border-radius:7px; }
  .muted-note{ color: var(--muted); font-size:13px; font-style: italic; }
  .footer-row{ display:grid; grid-template-columns: 1fr 1.3fr 1fr; gap: 16px; margin-top: 8px; }
  @media (max-width: 680px){ .footer-row{ grid-template-columns: 1fr; } }
  .fbox{ border-radius:8px; padding:16px 18px; border:1px solid; }
  .fbox.green{ background: var(--green-bg); border-color: var(--green-border); text-align:center; }
  .fbox.yellow{ background: var(--yellow-bg); border-color: var(--yellow-border); }
  .fbox.blue{ background: var(--blue-bg); border-color: var(--blue-border); }
  .fbox .sec-head h2{ font-size:12.5px; }
  .fbox.green .sec-head{ justify-content:center; }
  .fbox.green .icon-badge{ border-color: var(--green-text); color: var(--green-text); }
  .fbox.yellow .icon-badge{ border-color: var(--yellow-text); color: var(--yellow-text); }
  .fbox.blue .icon-badge{ border-color: var(--blue); color: var(--blue); }
  .nw-figure{ font-size:24px; font-weight:800; color: var(--green-text); margin: 8px 0 4px; }
  .nw-note{ font-size:11.5px; color: var(--muted); margin-bottom:4px; }
  .nw-alts{ text-align:left; font-size:11.5px; margin:6px 0 0; padding-left:16px; color:#3d4451; }
  .footnote{ text-align:center; font-size:11px; color: var(--muted); font-style:italic; margin-top:24px; }
  @media print{ .toolbar{ display:none; } body{ background:#fff; } }
"""


def _photo_box_html(photo_url: str = "") -> str:
    if photo_url:
        return f'<img src="{escape(photo_url)}" alt="Profile photo">'
    return (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">'
        '<circle cx="12" cy="8" r="3.6"/><path d="M4.5 20c0-4.1 3.4-7.5 7.5-7.5s7.5 3.4 7.5 7.5"/></svg>'
        '<span>Photo not included<br><small>(no verified photo URL supplied — use --photo-url)</small></span>'
    )


def render_html(profile: Profile, photo_url: str = "") -> str:
    """Render a Profile as a standalone HTML page matching the assignment's
    reference infographic layout, with a client-side Download PDF button.

    photo_url: optional, user-supplied URL to a photo of the person. Left
    blank by default — the pipeline does not auto-search for or attach
    photos, since automated name-to-photo matching is unreliable (wrong
    person for common names) and photo licensing can't be verified
    automatically. Pass a URL you've confirmed yourself if you want one.
    """
    slug = "-".join(profile.name.lower().split()) or "profile"
    theme = _pick_theme(profile)
    css = _CSS.replace("#14315e", theme["primary"]).replace("#0b1e3f", theme["primary_dark"])

    return _TEMPLATE.format(
        css=css,
        name=escape(profile.name),
        name_upper=escape(profile.name.upper()),
        filename=f"{slug}-profile.pdf",
        generated=escape(profile.generated_at.split("T")[0] if profile.generated_at else "N/A"),
        photo_box_inner=_photo_box_html(photo_url),
        sec_head_exec=_section_header("user", "Executive Summary"),
        exec_summary=escape(_val(profile.executive_summary)) + (
            "" if _na(profile.executive_summary) else _source_tag(profile.executive_summary.sources)
        ),
        sec_head_basic=_section_header("id", "Basic Details"),
        basic_details_table=_basic_details_row(profile),
        sec_head_bio=_section_header("book", "Biography / Summary"),
        biography=escape(_val(profile.biography)) + (
            "" if _na(profile.biography) else _source_tag(profile.biography.sources)
        ),
        sec_head_career=_section_header("chart", "Career Timeline"),
        career_timeline=_career_timeline_html(profile),
        sec_head_education=_section_header("cap", "Education"),
        education=_bullet_list_html(profile.education),
        sec_head_interests=_section_header("heart", "Interests"),
        interests=_bullet_list_html(profile.interests, two_col=True),
        sec_head_networth=_section_header("dollar", "Net Worth"),
        net_worth=_net_worth_html(profile.estimated_net_worth),
        sec_head_news=_section_header("news", "Recent News / Public Activities"),
        recent_news=_news_html(profile.recent_news),
        sec_head_refs=_section_header("link", "References / Source Links"),
        references=_references_html(profile.all_sources),
    )
