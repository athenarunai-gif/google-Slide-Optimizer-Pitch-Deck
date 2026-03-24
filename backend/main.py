"""FastAPI application entry point for google-slide-optimizer.

Start with:
    python -m uvicorn backend.main:app --reload --port 8000
(run from the google-slide-optimizer/ directory)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config.settings import settings
from backend.db.init_db import init_db
from backend.routes import analysis, auth, health, jobs, slides

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starting google-slide-optimizer backend...")
    await init_db()
    yield
    logger.info("Shutting down google-slide-optimizer backend.")


app = FastAPI(
    title="Google Slide Optimizer API",
    description="AI-powered pitch deck optimizer backed by Google Slides API and Claude.",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(slides.router)
app.include_router(jobs.router)
app.include_router(analysis.router)
