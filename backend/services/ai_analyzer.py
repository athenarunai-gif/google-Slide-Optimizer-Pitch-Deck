"""AI analysis service — single-pass text analysis via Claude tool_use."""
from __future__ import annotations

import logging

import anthropic

from backend.config.settings import settings
from backend.schemas.analysis import AnalysisResult, SlideIssue, SlideResult
from backend.schemas.presentation import ParsedPresentation

logger = logging.getLogger(__name__)

ANALYZE_TEXT_TOOL = {
    "name": "analyze_presentation_text",
    "description": "Analyse the text content of a Google Slides presentation and return structured feedback.",
    "input_schema": {
        "type": "object",
        "properties": {
            "global_score": {"type": "integer", "minimum": 0, "maximum": 100},
            "global_summary": {"type": "string"},
            "slide_results": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "slide_index": {"type": "integer"},
                        "score": {"type": "integer", "minimum": 0, "maximum": 100},
                        "issues": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "issue_type": {
                                        "type": "string",
                                        "enum": [
                                            "too_much_text", "missing_header", "weak_headline",
                                            "no_call_to_action", "missing_narrative", "inconsistent_structure",
                                        ],
                                    },
                                    "severity": {"type": "string", "enum": ["low", "medium", "high"]},
                                    "description": {"type": "string"},
                                    "suggested_fix": {"type": "string"},
                                },
                                "required": ["issue_type", "severity", "description", "suggested_fix"],
                            },
                        },
                    },
                    "required": ["slide_index", "score", "issues"],
                },
            },
        },
        "required": ["global_score", "global_summary", "slide_results"],
    },
}


def _build_prompt(presentation: ParsedPresentation) -> str:
    lines = [
        f"Presentation title: {presentation.title}",
        f"Total slides: {presentation.slide_count}",
        "",
        "Slide content:",
    ]
    for slide in presentation.slides:
        texts = []
        for shape in slide.shapes:
            if shape.text_content:
                texts.append(shape.text_content.strip())
        content = " | ".join(texts) if texts else "(no text content)"
        lines.append(f"  Slide {slide.index}: {content}")

    lines += [
        "",
        "Analyse this presentation. For slides with no text, assign score=50 and return issues=[].",
        "Be specific and actionable in suggested_fix values.",
    ]
    return "\n".join(lines)


async def analyze_presentation(
    job_id: str,
    presentation: ParsedPresentation,
) -> AnalysisResult:
    """Run Claude tool_use analysis on slide text. Returns structured AnalysisResult."""
    logger.info("Analysing presentation %s (%d slides) via Claude", presentation.presentation_id, presentation.slide_count)

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    prompt = _build_prompt(presentation)

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        tools=[ANALYZE_TEXT_TOOL],
        tool_choice={"type": "tool", "name": "analyze_presentation_text"},
        messages=[{"role": "user", "content": prompt}],
    )

    tool_block = next((b for b in response.content if b.type == "tool_use"), None)
    if not tool_block:
        raise ValueError("Claude did not return a tool_use block")

    data = tool_block.input

    slide_results = [
        SlideResult(
            slide_index=s["slide_index"],
            score=s["score"],
            issues=[SlideIssue(**i) for i in s.get("issues", [])],
        )
        for s in data["slide_results"]
    ]

    return AnalysisResult(
        job_id=job_id,
        presentation_id=presentation.presentation_id,
        global_score=data["global_score"],
        global_summary=data["global_summary"],
        slide_results=slide_results,
    )
