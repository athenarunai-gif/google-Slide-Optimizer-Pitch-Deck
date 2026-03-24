"""Slides routes.

POST /api/slides/import                — Import a Google Slides presentation.
GET  /api/slides/{presentation_id}     — Return parsed presentation details.
"""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.database import get_db
from backend.db.models import GsoJob, GsoPresentation, GsoUser
from backend.deps import get_current_user
from backend.schemas.presentation import ParsedPresentation
from backend.services.google_slides import GoogleSlidesClient
from backend.services.slide_parser import parse_presentation
from backend.services.analysis_job import run_analysis_job

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/slides", tags=["slides"])


class ImportRequest(BaseModel):
    google_presentation_id: str


class ImportResponse(BaseModel):
    presentation_id: str
    job_id: str
    title: str
    slide_count: int
    message: str


@router.post("/import", response_model=ImportResponse, status_code=status.HTTP_202_ACCEPTED)
async def import_presentation(
    body: ImportRequest,
    background_tasks: BackgroundTasks,
    current_user: GsoUser = Depends(get_current_user),
    authorization: str = Header(...),
    db: AsyncSession = Depends(get_db),
) -> ImportResponse:
    """Import a Google Slides presentation and kick off background analysis."""
    access_token = authorization.removeprefix("Bearer ")

    client = GoogleSlidesClient(access_token)
    try:
        raw = await asyncio.get_event_loop().run_in_executor(
            None, client.get_presentation, body.google_presentation_id
        )
    except Exception as exc:
        logger.error("Failed to fetch presentation %s: %s", body.google_presentation_id, exc)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not fetch presentation from Google: {exc}",
        )

    parsed: ParsedPresentation = parse_presentation(raw)

    presentation = GsoPresentation(
        owner_id=current_user.id,
        google_presentation_id=body.google_presentation_id,
        title=parsed.title,
        slide_count=parsed.slide_count,
        raw_json=json.dumps(raw),
    )
    db.add(presentation)
    await db.flush()

    job = GsoJob(presentation_id=presentation.id, status="pending")
    db.add(job)
    await db.flush()

    background_tasks.add_task(run_analysis_job, job.id, presentation.id)

    logger.info("Imported presentation %s (%d slides), job %s queued",
                presentation.id, parsed.slide_count, job.id)

    return ImportResponse(
        presentation_id=presentation.id,
        job_id=job.id,
        title=parsed.title,
        slide_count=parsed.slide_count,
        message="Presentation imported. Analysis job queued.",
    )


@router.get("/{presentation_id}", response_model=ParsedPresentation)
async def get_presentation(
    presentation_id: str,
    db: AsyncSession = Depends(get_db),
) -> ParsedPresentation:
    """Return the parsed presentation for a given internal ID."""
    row = await db.get(GsoPresentation, presentation_id)
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Presentation not found",
        )
    if not row.raw_json:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Presentation raw data unavailable",
        )

    return parse_presentation(json.loads(row.raw_json))


class PresentationSummary(BaseModel):
    id: str
    google_presentation_id: str
    title: str
    slide_count: int
    created_at: datetime
    latest_job_status: Optional[str] = None
    latest_job_id: Optional[str] = None


@router.get("", response_model=list[PresentationSummary])
async def list_presentations(
    current_user: GsoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[PresentationSummary]:
    """List all presentations for the current user, most recent first."""
    result = await db.execute(
        select(GsoPresentation)
        .where(GsoPresentation.owner_id == current_user.id)
        .order_by(GsoPresentation.created_at.desc())
    )
    presentations = result.scalars().all()

    summaries = []
    for p in presentations:
        job_result = await db.execute(
            select(GsoJob)
            .where(GsoJob.presentation_id == p.id)
            .order_by(GsoJob.created_at.desc())
            .limit(1)
        )
        latest_job = job_result.scalar_one_or_none()
        summaries.append(
            PresentationSummary(
                id=p.id,
                google_presentation_id=p.google_presentation_id,
                title=p.title,
                slide_count=p.slide_count,
                created_at=p.created_at,
                latest_job_status=latest_job.status if latest_job else None,
                latest_job_id=latest_job.id if latest_job else None,
            )
        )
    return summaries
