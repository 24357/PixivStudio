from __future__ import annotations

from fastapi import APIRouter

from ..runtime import pixiv

router = APIRouter(prefix="/api/v1/following", tags=["following"])


@router.get("")
@router.get("/")
def get_following(refresh: bool = False):
    return pixiv.get_following(refresh=refresh)
