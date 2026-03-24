import logging

from backend.db.database import Base, engine
from backend.db import models  # noqa: F401 — registers ORM models

logger = logging.getLogger(__name__)


async def init_db() -> None:
    logger.info("Initialising database schema...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database schema ready.")
