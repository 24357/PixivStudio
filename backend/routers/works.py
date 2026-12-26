from __future__ import annotations

from fastapi import APIRouter

from ..runtime import pixiv

router = APIRouter(prefix="/api/v1/works", tags=["works"])


@router.get("/{work_id}")
def get_work(work_id: int):
    return pixiv.get_work_detail(work_id)


@router.get("/{work_id}/pages")
def get_work_pages(work_id: int):
    return {"pages": pixiv.get_work_pages(work_id)}

