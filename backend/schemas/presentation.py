from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class SlideShape(BaseModel):
    shape_id: str
    shape_type: str
    text: Optional[str] = None
    width: Optional[float] = None
    height: Optional[float] = None
    x: Optional[float] = None
    y: Optional[float] = None


class ParsedSlide(BaseModel):
    index: int
    slide_id: str
    title: Optional[str] = None
    shapes: List[SlideShape] = Field(default_factory=list)
    speaker_notes: Optional[str] = None
    thumbnail_url: Optional[str] = None


class ParsedPresentation(BaseModel):
    presentation_id: str
    title: str
    slide_count: int
    slides: List[ParsedSlide] = Field(default_factory=list)
