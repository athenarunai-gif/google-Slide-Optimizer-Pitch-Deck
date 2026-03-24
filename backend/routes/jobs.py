"""Jobs routes.

GET /api/jobs/{job_id} — Return job status and results if complete.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.database import get_db
from backend.db.models import GsoAnalysisResult, GsoJob, GsoPresentation, GsoUser
from backend.deps import get_current_user
from backend.schemas.jobs import JobStatus

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobDetailResponse(BaseModel):
    job: JobStatus
    results: Optional[List[Dict[str, Any]]] = None


@router.get("/{job_id}", response_model=JobDetailResponse)
async def get_job(
    job_id: str,
    current_user: GsoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetailResponse:
    """Return job status for the authenticated user."""
    job = await db.get(GsoJob, job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    # Verify ownership via presentation
    presentation = await db.get(GsoPresentation, job.presentation_id)
    if not presentation or presentation.owner_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")

    job_status = JobStatus(
        job_id=job.id,
        presentation_id=job.presentation_id,
        status=job.status,
        error=job.error,
        started_at=job.started_at,
        finished_at=job.finished_at,
        created_at=job.created_at,
    )

    results: Optional[List[Dict[str, Any]]] = None
    if job.status == "completed":
        rows = await db.execute(
            select(GsoAnalysisResult)
            .where(GsoAnalysisResult.job_id == job_id)
            .order_by(GsoAnalysisResult.slide_index)
        )
        analysis_rows = rows.scalars().all()
        results = [
            {
                "slide_index": r.slide_index,
                "score": json.loads(r.score_json) if r.score_json else None,
            }
            for r in analysis_rows
        ]

    return JobDetailResponse(job=job_status, results=results)
