"""Background analysis job runner.

Called as a fire-and-forget background task from the /slides/import endpoint.
Phase 1: stores stub analysis results in the database.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.database import async_session_factory
from backend.db.models import GsoAnalysisResult, GsoJob, GsoPresentation
from backend.schemas.presentation import ParsedPresentation
from backend.services.ai_analyzer import analyze_presentation
from backend.services.slide_parser import parse_presentation

logger = logging.getLogger(__name__)


async def run_analysis_job(job_id: str, presentation_id: str) -> None:
    """Entry point for the background analysis task.

    Opens its own DB session so it can run independently of the request lifecycle.
    """
    async with async_session_factory() as session:
        try:
            await _run(session, job_id, presentation_id)
        except Exception as exc:
            logger.exception("Analysis job %s failed: %s", job_id, exc)
            await _mark_failed(session, job_id, str(exc))


async def _run(
    session: AsyncSession, job_id: str, presentation_id: str
) -> None:
    # Mark job as running
    job = await session.get(GsoJob, job_id)
    if not job:
        logger.error("Job %s not found", job_id)
        return

    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    await session.commit()

    # Load presentation raw JSON
    presentation_row = await session.get(GsoPresentation, presentation_id)
    if not presentation_row or not presentation_row.raw_json:
        raise ValueError(f"Presentation {presentation_id} has no raw JSON")

    raw = json.loads(presentation_row.raw_json)
    parsed: ParsedPresentation = parse_presentation(raw)

    # Run (stub) analysis
    result = await analyze_presentation(job_id, parsed)

    # Persist per-slide results
    for slide_result in result.slide_results:
        analysis_row = GsoAnalysisResult(
            job_id=job_id,
            slide_index=slide_result.slide_index,
            score_json=slide_result.model_dump_json(),
            suggestions_json="",  # unused this iteration
        )
        session.add(analysis_row)

    # Store global fields on the job row
    job.global_score = result.global_score
    job.global_summary = result.global_summary
    job.status = "completed"
    job.finished_at = datetime.now(timezone.utc)
    await session.commit()
    logger.info("Analysis job %s completed. Global score: %d", job_id, result.global_score)


async def _mark_failed(
    session: AsyncSession, job_id: str, error: str
) -> None:
    job = await session.get(GsoJob, job_id)
    if job:
        job.status = "failed"
        job.error = error
        job.finished_at = datetime.now(timezone.utc)
        await session.commit()
