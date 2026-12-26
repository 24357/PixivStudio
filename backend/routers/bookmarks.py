from __future__ import annotations

from fastapi import APIRouter

from ..runtime import discovery

router = APIRouter(prefix="/api/v1/bookmarks", tags=["bookmarks"])


@router.get("")
@router.get("/")
def get_bookmarks(tag: str = "", page: int = 1):
    return discovery.get_bookmarks(tag=tag, page=page)
