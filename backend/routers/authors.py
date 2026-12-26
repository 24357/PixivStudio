from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..runtime import pixiv

router = APIRouter(prefix="/api/v1/authors", tags=["authors"])


class ResolveRequest(BaseModel):
    input: str


@router.post("/resolve")
def resolve_author(payload: ResolveRequest):
    return pixiv.resolve_author_input(payload.input)


@router.get("/{author_id}")
def get_author(author_id: int, refresh: bool = False):
    return pixiv.get_author(author_id, refresh=refresh)

