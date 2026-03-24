"""Analysis routes.

GET /api/analysis/{job_id} — Return assembled analysis result for a completed job.
"""
from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.database import get_db
from backend.db.models import GsoAnalysisResult, GsoJob, GsoPresentation, GsoUser
from backend.deps import get_current_user
from backend.schemas.analysis import SlideResult

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/analysis", tags=["analysis"])


class FullAnalysisResponse(BaseModel):
    job_id: str
    status: str
    presentation_id: str
    global_score: Optional[int] = None
    global_summary: Optional[str] = None
    slide_results: list[SlideResult] = []
    error: Optional[str] = None


@router.get("/{job_id}", response_model=FullAnalysisResponse)
async def get_analysis(
    job_id: str,
    current_user: GsoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FullAnalysisResponse:
    """Return analysis result for a job owned by the current user."""
    job = await db.get(GsoJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")

    presentation = await db.get(GsoPresentation, job.presentation_id)
    if not presentation or presentation.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")

    # Return status for non-completed jobs (lets frontend show failed/pending states)
    if job.status != "completed":
        return FullAnalysisResponse(
            job_id=job_id,
            status=job.status,
            presentation_id=job.presentation_id,
            error=job.error,
        )

    rows = await db.execute(
        select(GsoAnalysisResult)
        .where(GsoAnalysisResult.job_id == job_id)
        .order_by(GsoAnalysisResult.slide_index)
    )
    analysis_rows = rows.scalars().all()
    slide_results = [
        SlideResult.model_validate_json(row.score_json)
        for row in analysis_rows
        if row.score_json
    ]

    return FullAnalysisResponse(
        job_id=job_id,
        status="completed",
        presentation_id=job.presentation_id,
        global_score=job.global_score,
        global_summary=job.global_summary,
        slide_results=slide_results,
    )
