"""Phase 1 stub: returns placeholder analysis without real AI calls.

Phase 2 will wire this to the Anthropic Claude API.
"""
from __future__ import annotations

import logging
import uuid

from backend.schemas.analysis import AnalysisResult, SlideScore, TransformationSuggestion
from backend.schemas.presentation import ParsedPresentation

logger = logging.getLogger(__name__)


async def analyze_presentation(
    job_id: str,
    presentation: ParsedPresentation,
) -> AnalysisResult:
    """Return stub analysis for every slide.

    Phase 1: placeholder scores + one generic suggestion per slide.
    Phase 2: replace with Claude API calls.
    """
    logger.info(
        "Analyzing presentation %s (%d slides) — Phase 1 stub",
        presentation.presentation_id,
        presentation.slide_count,
    )

    scores: list[SlideScore] = []
    suggestions: list[TransformationSuggestion] = []

    for slide in presentation.slides:
        scores.append(
            SlideScore(
                clarity=7.0,
                hierarchy=6.5,
                readability=7.5,
                pitch_readiness=6.0,
                overall=6.75,
            )
        )
        suggestions.append(
            TransformationSuggestion(
                suggestion_id=str(uuid.uuid4()),
                slide_index=slide.index,
                category="layout",
                title="[Phase 1 Stub] Improve visual hierarchy",
                description=(
                    "This is a placeholder suggestion. In Phase 2, Claude will analyse "
                    "each slide and provide shape-level transformation instructions."
                ),
                priority="medium",
                shape_instructions=[],
            )
        )

    return AnalysisResult(
        job_id=job_id,
        presentation_id=presentation.presentation_id,
        slide_scores=scores,
        suggestions=suggestions,
        summary=(
            f"Phase 1 stub analysis complete. {presentation.slide_count} slides evaluated "
            "with placeholder scores. Connect Anthropic API key for real analysis."
        ),
    )
