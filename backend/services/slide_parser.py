"""Parse raw Google Slides API JSON into our domain models."""
from __future__ import annotations

import logging
from typing import Any, Optional

from backend.schemas.presentation import ParsedPresentation, ParsedSlide, SlideShape

logger = logging.getLogger(__name__)


def _extract_text(element: dict[str, Any]) -> Optional[str]:
    """Recursively extract all text from a page element."""
    text_content = element.get("shape", {}).get("text", {})
    if not text_content:
        return None
    parts: list[str] = []
    for run in text_content.get("textElements", []):
        value = run.get("textRun", {}).get("content", "")
        if value:
            parts.append(value)
    return "".join(parts).strip() or None


def _parse_element(element: dict[str, Any]) -> Optional[SlideShape]:
    """Turn a page element into a SlideShape."""
    obj_id = element.get("objectId", "")
    shape_type = (
        element.get("shape", {})
        .get("shapeType", "UNKNOWN")
    )
    transform = element.get("transform", {})
    size = element.get("size", {})

    width = size.get("width", {}).get("magnitude")
    height = size.get("height", {}).get("magnitude")
    x = transform.get("translateX")
    y = transform.get("translateY")

    return SlideShape(
        shape_id=obj_id,
        shape_type=shape_type,
        text=_extract_text(element),
        width=width,
        height=height,
        x=x,
        y=y,
    )


def parse_presentation(raw: dict[str, Any]) -> ParsedPresentation:
    """Convert the raw Slides API response to a ParsedPresentation."""
    presentation_id = raw.get("presentationId", "")
    title = raw.get("title", "Untitled Presentation")
    slides_raw = raw.get("slides", [])

    parsed_slides: list[ParsedSlide] = []
    for idx, slide in enumerate(slides_raw):
        page_elements = slide.get("pageElements", [])
        shapes = [
            _parse_element(el)
            for el in page_elements
            if el.get("shape")
        ]
        # Extract speaker notes
        notes_page = slide.get("slideProperties", {}).get("notesPage", {})
        notes_text: Optional[str] = None
        for el in notes_page.get("pageElements", []):
            t = _extract_text(el)
            if t:
                notes_text = t
                break

        # Best-effort title extraction (first text-containing shape)
        slide_title: Optional[str] = None
        for shape in shapes:
            if shape and shape.text:
                slide_title = shape.text[:100]
                break

        parsed_slides.append(
            ParsedSlide(
                index=idx,
                slide_id=slide.get("objectId", f"slide_{idx}"),
                title=slide_title,
                shapes=[s for s in shapes if s is not None],
                speaker_notes=notes_text,
            )
        )

    return ParsedPresentation(
        presentation_id=presentation_id,
        title=title,
        slide_count=len(parsed_slides),
        slides=parsed_slides,
    )
