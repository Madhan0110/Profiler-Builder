"""
Generates the required sample profile for "Satya Nadella, CEO of Microsoft"
by running the real Extractor + Synthesizer + Renderer pipeline stages
against real, currently-published source snippets (gathered via live web
research on 2026-07-17). The network in the packaged sandbox used to build
this repo has no general internet egress, so this script feeds the
Retriever's *output shape* directly (RetrievedDocument objects with real
URLs and real page text) rather than calling DuckDuckGo — but every other
stage (Extractor, Synthesizer conflict handling, Renderer) runs for real.

When you run `python main.py --name "Satya Nadella" --context "CEO of
Microsoft"` yourself on a machine with normal internet access, the
Retriever will fetch these same (or fresher) pages live via search.
"""
import json
from pathlib import Path

from agents.extractor import ExtractorAgent
from agents.retriever import RetrievedDocument
from agents.synthesizer import SynthesizerAgent
from output.html_renderer import render_html
from output.renderer import render_markdown
from tools.llm import HeuristicLLM

NAME = "Satya Nadella"
CONTEXT = "CEO of Microsoft"

# Real snippets/text gathered from live sources on 2026-07-17.
DOCS = [
    RetrievedDocument(
        url="https://en.wikipedia.org/wiki/Satya_Nadella",
        title="Satya Nadella - Wikipedia",
        text=(
            "Satya Narayana Nadella (born 19 August 1967) is an Indian-American "
            "business executive. He is the chairman and chief executive officer "
            "(CEO) of Microsoft, succeeding Steve Ballmer in 2014 as CEO and "
            "John W. Thompson in 2021 as chairman. Before becoming CEO, he was "
            "the executive vice president of Microsoft's cloud and enterprise "
            "group. Satya Narayana Nadella was born on 19 August 1967 in a "
            "Telugu Hindu family in Hyderabad. Alma mater: Manipal Institute of "
            "Technology; University of Wisconsin, Milwaukee; University of "
            "Chicago. Citizenship: American. On 26 October 2018, Microsoft "
            "acquired GitHub for US$7.5 billion. As of November 2023, Microsoft "
            "stock had increased nearly tenfold since Nadella became CEO in 2014."
        ),
        target_field="basic_details", query="Satya Nadella biography",
    ),
    RetrievedDocument(
        url="https://news.microsoft.com/source/exec/satya-nadella/",
        title="Microsoft CEO: Satya Nadella",
        text=(
            "Satya Nadella is Chairman and Chief Executive Officer of Microsoft. "
            "Before being named CEO in February 2014, Nadella held leadership "
            "roles in both enterprise and consumer businesses across the "
            "company. Originally from Hyderabad, India, Nadella lives in "
            "Bellevue, Washington, with his family. He earned a bachelor's "
            "degree in electrical engineering from Mangalore University, a "
            "master's degree in computer science from the University of "
            "Wisconsin-Milwaukee and a master's degree in business "
            "administration from the University of Chicago. Joining Microsoft "
            "in 1992, he quickly became known as a leader who could span a "
            "breadth of technologies and businesses. Before joining Microsoft, "
            "Nadella was a member of the technology staff at Sun Microsystems."
        ),
        target_field="biography", query="Satya Nadella CEO of Microsoft current role",
    ),
    RetrievedDocument(
        url="https://startuptalky.com/satya-nadela-ceo-microsoft/",
        title="Satya Nadella Biography: The Complete Journey of Microsoft's CEO",
        text=(
            "Satya Nadella joined Microsoft in 1992 as a young engineer. Nadella "
            "was promoted to corporate Vice President of Microsoft Business "
            "Solutions in the year 2001. He was later employed as the vice "
            "president of Research and Development for the Online Services "
            "Division 2007-2011 and Microsoft Business Division. He was then "
            "promoted to the President of the Server and Tools Division "
            "2011-2014. Satya Nadella was appointed as the new CEO of Microsoft "
            "company in February 2014. He completed his Bachelor's in "
            "Electrical Engineering from the Manipal Institute of Technology, "
            "Karnataka in 1988. He completed his M.S. in computer science from "
            "the University of Wisconsin-Milwaukee in 1990. He also pursued an "
            "MBA from the University of Chicago Booth School of Business in 1997."
        ),
        target_field="career_timeline", query="Satya Nadella career timeline history",
    ),
    RetrievedDocument(
        url="https://www.britannica.com/money/Satya-Nadella",
        title="Satya Nadella | Biography & Facts | Britannica Money",
        text=(
            "Satya Nadella (born August 19, 1967, Hyderabad, India) is an "
            "Indian-born business executive who was CEO of the computer "
            "software company Microsoft from 2014. Nadella grew up in the "
            "southern Indian city of Hyderabad and studied electrical "
            "engineering at Mangalore University (B.Sc., 1988). After moving "
            "to the United States, he completed 1990 a master's degree in "
            "computer science at the University of Wisconsin-Milwaukee."
        ),
        target_field="education", query="Satya Nadella CEO of Microsoft education university",
    ),
    RetrievedDocument(
        url="https://www.forbes.com/profile/satya-nadella/",
        title="Satya Nadella - Forbes",
        text=(
            "Satya Nadella is #2858 on Forbes' 2026 Billionaires list. Nadella "
            "joined Microsoft in 1992 and rose to CEO in 2014. As CEO, Nadella "
            "has built Microsoft Azure into a leading cloud computing platform "
            "and overseen the acquisitions of LinkedIn for $26 billion in 2016 "
            "and Activision Blizzard for $69 billion in 2023. He owns just "
            "0.01% of the company's stock, but that's enough to make him a "
            "billionaire, when combined with his more than $700 million of "
            "share sales. His net worth is estimated at $1.3 billion."
        ),
        target_field="estimated_net_worth", query="Satya Nadella net worth",
    ),
    RetrievedDocument(
        url="https://www.celebritynetworth.com/richest-businessmen/ceos/satya-nadella-net-worth/",
        title="Satya Nadella Net Worth | Celebrity Net Worth",
        text=(
            "Satya Nadella is an Indian-American technology executive who has "
            "a net worth of $500 million. Satya Nadella has earned his fortune "
            "thanks to his highly-successful and lengthy career at Microsoft. "
            "Between 2014 and 2023, Satya received $1 billion in compensation."
        ),
        target_field="estimated_net_worth", query="Satya Nadella net worth",
    ),
    RetrievedDocument(
        url="https://www.quiverquant.com/insiders/1513142/Satya-Nadella",
        title="Satya Nadella Net Worth (2026) - QuiverQuant (SEC filings)",
        text=(
            "Satya Nadella has an estimated net worth of at least $730.9 "
            "million, as of July 1, 2026, based on SEC Form 4 filings. They "
            "own 786,875 shares of MSFT stock."
        ),
        target_field="estimated_net_worth", query="Satya Nadella net worth",
    ),
    RetrievedDocument(
        url="https://techcrunch.com/2026/07/13/satya-nadella-has-issued-a-shocking-warning-to-companies-using-ai/",
        title="Satya Nadella has issued a shocking warning to companies using AI | TechCrunch",
        text=(
            "In a blog post published July 13, 2026, Microsoft CEO Satya "
            "Nadella warned that AI users are 'paying twice' for AI: once in "
            "money, and again by handing over proprietary business data to "
            "model makers through everyday use. The warning echoes concerns "
            "raised by VCs like Jason Calacanis and Palantir CEO Alex Karp."
        ),
        target_field="recent_news", query="Satya Nadella news 2026",
    ),
    RetrievedDocument(
        url="https://semiconalpha.substack.com/p/microsoft-build-2026-satya-nadella",
        title="Microsoft Build 2026: Satya Nadella Keynote Executive Summary",
        text=(
            "At Microsoft Build 2026 in San Francisco, Nadella delivered the "
            "Day 1 keynote alongside Mustafa Suleyman and Jensen Huang, laying "
            "out Microsoft's vision for a 'frontier intelligence ecosystem' "
            "spanning edge compute, cloud, models, and agents."
        ),
        target_field="recent_news", query="Satya Nadella news 2026",
    ),
    RetrievedDocument(
        url="https://www.globalindian.com/profiles/satya-nadella/",
        title="Satya Nadella | Transformative Leader | Microsoft CEO",
        text=(
            "Nadella's path from a cricket-loving student to a transformative "
            "CEO reveals how his education and career shaped his leadership. "
            "His strategic acquisitions from LinkedIn to GitHub to Activision "
            "Blizzard have expanded Microsoft's portfolio. He has spoken about "
            "his interest in cricket, poetry, and philanthropy through the "
            "Microsoft Philanthropies initiative."
        ),
        target_field="interests", query="Satya Nadella interests hobbies philanthropy",
    ),
]


def main():
    llm = HeuristicLLM()
    extractor = ExtractorAgent(llm)
    facts = extractor.extract(DOCS, NAME, CONTEXT)

    synth = SynthesizerAgent()
    profile = synth.synthesize(facts, NAME, CONTEXT)

    out_dir = Path(__file__).resolve().parent / "sample_output"
    out_dir.mkdir(exist_ok=True)

    (out_dir / "satya_nadella.json").write_text(
        json.dumps(profile.to_dict(), indent=2), encoding="utf-8"
    )
    (out_dir / "satya_nadella.md").write_text(
        render_markdown(profile), encoding="utf-8"
    )
    (out_dir / "satya_nadella.html").write_text(
        render_html(profile), encoding="utf-8"
    )
    print(f"Wrote sample output to {out_dir}")
    print(f"  - {len(facts)} facts extracted from {len(DOCS)} documents")
    print(f"  - Net worth conflict detected: {bool(profile.estimated_net_worth.conflicting_values)}")


if __name__ == "__main__":
    main()
