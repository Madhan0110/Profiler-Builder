"""
Data schema for the Profile Builder pipeline.

Every "fact" that flows through the pipeline is wrapped in a SourcedValue so
it always carries provenance (which URL it came from) and a confidence
rating. This is what lets the Synthesizer surface conflicts instead of
silently picking a winner, and lets the renderer print inline citations.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import List, Optional
from enum import Enum


class Confidence(str, Enum):
    HIGH = "High"          # 2+ independent sources agree
    MEDIUM = "Medium"      # 1 authoritative source (e.g. Wikipedia, company site)
    LOW = "Low/Unverified"  # single weak source, or sources conflict
    NONE = "Not publicly available"


@dataclass
class Source:
    url: str
    title: str = ""
    published: Optional[str] = None  # ISO date string if known

    def to_dict(self):
        return asdict(self)


@dataclass
class SourcedValue:
    """A single fact/value plus everywhere it was seen."""
    value: str
    sources: List[Source] = field(default_factory=list)
    confidence: Confidence = Confidence.LOW
    conflicting_values: List["SourcedValue"] = field(default_factory=list)

    def to_dict(self):
        d = {
            "value": self.value,
            "confidence": self.confidence.value,
            "sources": [s.to_dict() for s in self.sources],
        }
        if self.conflicting_values:
            d["conflicting_values"] = [c.to_dict() for c in self.conflicting_values]
        return d


def not_available() -> SourcedValue:
    return SourcedValue(value="Not publicly available", sources=[], confidence=Confidence.NONE)


@dataclass
class CareerEvent:
    year: str
    description: str
    sources: List[Source] = field(default_factory=list)

    def to_dict(self):
        return {
            "year": self.year,
            "description": self.description,
            "sources": [s.to_dict() for s in self.sources],
        }


@dataclass
class BasicDetails:
    full_name: SourcedValue = field(default_factory=not_available)
    nationality: SourcedValue = field(default_factory=not_available)
    current_role: SourcedValue = field(default_factory=not_available)
    industry: SourcedValue = field(default_factory=not_available)
    current_city: SourcedValue = field(default_factory=not_available)
    current_country: SourcedValue = field(default_factory=not_available)

    def to_dict(self):
        return {k: v.to_dict() for k, v in asdict_shallow(self).items()}


def asdict_shallow(obj):
    """Return {field_name: field_value} without recursing into SourcedValue."""
    return {k: getattr(obj, k) for k in obj.__dataclass_fields__}


@dataclass
class Profile:
    name: str
    context: str
    executive_summary: SourcedValue = field(default_factory=not_available)
    basic_details: BasicDetails = field(default_factory=BasicDetails)
    biography: SourcedValue = field(default_factory=not_available)
    career_timeline: List[CareerEvent] = field(default_factory=list)
    education: List[SourcedValue] = field(default_factory=list)
    interests: List[SourcedValue] = field(default_factory=list)
    estimated_net_worth: SourcedValue = field(default_factory=not_available)
    recent_news: List[SourcedValue] = field(default_factory=list)
    all_sources: List[Source] = field(default_factory=list)
    generated_at: str = ""

    def to_dict(self):
        return {
            "name": self.name,
            "context": self.context,
            "generated_at": self.generated_at,
            "executive_summary": self.executive_summary.to_dict(),
            "basic_details": self.basic_details.to_dict(),
            "biography": self.biography.to_dict(),
            "career_timeline": [c.to_dict() for c in self.career_timeline],
            "education": [e.to_dict() for e in self.education],
            "interests": [i.to_dict() for i in self.interests],
            "estimated_net_worth": self.estimated_net_worth.to_dict(),
            "recent_news": [n.to_dict() for n in self.recent_news],
            "references": [s.to_dict() for s in self.all_sources],
        }


@dataclass
class ExtractedFact:
    """Raw output of the Extractor agent, before synthesis/merging."""
    field_name: str          # e.g. "nationality", "net_worth", "education"
    value: str
    source: Source
    raw_snippet: str = ""
