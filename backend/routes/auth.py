"""Authentication routes.

POST /api/auth/token  — Accept a Google OAuth access token, look up or create the user.
GET  /api/auth/me     — Return the current user profile.
"""
from __future__ import annotations

import logging
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.database import get_db
from backend.db.models import GsoUser
from backend.deps import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"


class TokenRequest(BaseModel):
    access_token: str


class UserResponse(BaseModel):
    id: str
    email: str
    name: Optional[str] = None
    picture: Optional[str] = None


async def _fetch_google_userinfo(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired Google access token",
            )
        return resp.json()


@router.post("/token", response_model=UserResponse)
async def exchange_token(
    body: TokenRequest,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """Accept a Google OAuth access token and return the app user record."""
    userinfo = await _fetch_google_userinfo(body.access_token)

    google_sub = userinfo.get("sub")
    if not google_sub:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not retrieve user sub from Google",
        )

    # Upsert user
    result = await db.execute(
        select(GsoUser).where(GsoUser.google_sub == google_sub)
    )
    user = result.scalar_one_or_none()

    if user is None:
        user = GsoUser(
            google_sub=google_sub,
            email=userinfo.get("email", ""),
            name=userinfo.get("name"),
            picture=userinfo.get("picture"),
        )
        db.add(user)
        await db.flush()
        logger.info("Created new user %s", user.email)
    else:
        user.email = userinfo.get("email", user.email)
        user.name = userinfo.get("name", user.name)
        user.picture = userinfo.get("picture", user.picture)

    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        picture=user.picture,
    )


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: GsoUser = Depends(get_current_user),
) -> UserResponse:
    """Return the current user from Bearer token."""
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        picture=current_user.picture,
    )
