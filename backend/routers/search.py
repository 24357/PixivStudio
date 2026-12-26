from __future__ import annotations

from fastapi import APIRouter

from ..runtime import db, discovery
from ..gallery_sources import search_all

router = APIRouter(prefix="/api/v1/search", tags=["search"])


@router.get("/global")
def search_global(q: str = "", limit: int = 8):
    text = str(q or "").strip()
    if not text:
        return {"query": "", "authors": [], "works": [], "media": []}
    return {
        "query": text,
        "authors": db.search_authors(text, 6),
        "works": db.search_works(text, 6),
        "media": search_all(text, limit),
    }


@router.get("")
@router.get("/")
def search_works(
    q: str,
    page: int = 1,
    order: str = "date_d",
    mode: str = "all",
    search_mode: str = "s_tag",
):
    return discovery.search_works(
        q,
        page=page,
        order=order,
        mode=mode,
        search_mode=search_mode,
    )
