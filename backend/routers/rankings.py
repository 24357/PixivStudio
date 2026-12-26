from __future__ import annotations

from fastapi import APIRouter

from ..runtime import rankings

router = APIRouter(prefix="/api/v1/rankings", tags=["rankings"])


@router.get("")
@router.get("/")
def get_ranking(
    period: str = "day",
    content: str = "all",
    special: str = "general",
    r18: bool = False,
    page: int = 1,
    date: str | None = None,
    refresh: bool = False,
):
    return rankings.get_ranking(
        period=period,
        content=content,
        special=special,
        r18=r18,
        page=page,
        date=date,
        refresh=refresh,
    )


@router.get("/capabilities")
def get_capabilities():
    return rankings.capabilities()
