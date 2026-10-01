"""Report model (spec §31, §48, §61)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ReportSection(BaseModel):
    """One of the 14 mandatory sections in a SemenVision report."""

    model_config = ConfigDict(extra="forbid")

    title: str
    body: str = ""
    figures: list[str] = Field(
        default_factory=list,
        description="Image paths or PNG references to embed.",
    )
    tables: list[dict] = Field(default_factory=list)


class Report(BaseModel):
    """The 14-section clinical-style report generated for one analysis.

    ``llm_interpretation`` may be ``None`` if no Groq key is configured.
    ``prototype_disclaimer`` is always present and always rendered.
    """

    model_config = ConfigDict(extra="forbid")

    id: UUID
    analysis_id: UUID
    sections: list[ReportSection] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=datetime.utcnow)
    llm_interpretation: str | None = None
    llm_error: str | None = Field(
        default=None,
        description="Set when LLM call failed or key was missing.",
    )
    prototype_disclaimer: str = (
        "RESEARCH PROTOTYPE — outputs are produced by a deterministic "
        "demonstration engine and are NOT clinically validated."
    )
