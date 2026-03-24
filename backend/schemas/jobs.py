from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class JobStatus(BaseModel):
    job_id: str
    presentation_id: str
    status: str  # pending | running | completed | failed
    error: Optional[str] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    created_at: datetime


class JobResponse(BaseModel):
    job_id: str
    status: str
    message: str = ""
