from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class GsoUser(Base):
    __tablename__ = "gso_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    google_sub: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    picture: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    presentations: Mapped[List["GsoPresentation"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )


class GsoPresentation(Base):
    __tablename__ = "gso_presentations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    owner_id: Mapped[str] = mapped_column(ForeignKey("gso_users.id"), index=True)
    google_presentation_id: Mapped[str] = mapped_column(String(255), index=True)
    title: Mapped[str] = mapped_column(String(512))
    slide_count: Mapped[int] = mapped_column(Integer, default=0)
    raw_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    owner: Mapped["GsoUser"] = relationship(back_populates="presentations")
    jobs: Mapped[List["GsoJob"]] = relationship(
        back_populates="presentation", cascade="all, delete-orphan"
    )


class GsoJob(Base):
    __tablename__ = "gso_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    presentation_id: Mapped[str] = mapped_column(
        ForeignKey("gso_presentations.id"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending"
    )  # pending | running | completed | failed
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    global_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    global_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    presentation: Mapped["GsoPresentation"] = relationship(back_populates="jobs")
    results: Mapped[List["GsoAnalysisResult"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class GsoAnalysisResult(Base):
    __tablename__ = "gso_analysis_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    job_id: Mapped[str] = mapped_column(ForeignKey("gso_jobs.id"), index=True)
    slide_index: Mapped[int] = mapped_column(Integer)
    score_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    suggestions_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    job: Mapped["GsoJob"] = relationship(back_populates="results")
