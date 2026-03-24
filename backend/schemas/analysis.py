from __future__ import annotations

from typing import Any, Dict, List

from pydantic import BaseModel, Field


class SlideScore(BaseModel):
    clarity: float = Field(ge=0.0, le=10.0)
    hierarchy: float = Field(ge=0.0, le=10.0)
    readability: float = Field(ge=0.0, le=10.0)
    pitch_readiness: float = Field(ge=0.0, le=10.0)
    overall: float = Field(ge=0.0, le=10.0)


class TransformationSuggestion(BaseModel):
    suggestion_id: str
    slide_index: int
    category: str  # e.g. "layout", "typography", "content", "visual"
    title: str
    description: str
    priority: str = "medium"  # low | medium | high
    shape_instructions: List[Dict[str, Any]] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    job_id: str
    presentation_id: str
    slide_scores: List[SlideScore] = Field(default_factory=list)
    suggestions: List[TransformationSuggestion] = Field(default_factory=list)
    summary: str = ""
