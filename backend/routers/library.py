from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from .. import gallery_sources
from ..runtime import db, wallpapers
from ..timeutil import local_datetime_text, local_date

router = APIRouter(prefix="/api/v1/library", tags=["library"])


def _library_payload(item: dict) -> dict:
    folder = str(item.get("folder") or "")
    date_utc = str(item.get("date_utc") or "")
    return {
        **item,
        "date_local": local_date(date_utc) if date_utc else "",
        "datetime_local": local_datetime_text(date_utc) if date_utc else "",
        "folder_exists": bool(folder and Path(folder).is_dir()),
        "work_url": f"https://www.pixiv.net/artworks/{item.get('work_id')}",
    }


@router.get("")
@router.get("/")
def list_library():
    items = [_library_payload(item) for item in db.list_library("illust")]
    return {
        "items": items,
        "summary": db.library_summary("illust"),
    }


@router.get("/image")
def local_library_image(
    path: str = Query(...),
    gallery: str = "",
    max_size: int | None = Query(default=None, ge=0, le=8192),
):
    image_path, media_type = gallery_sources.service(gallery).serve_image(path, max_size)
    return FileResponse(
        image_path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=3600"},
    )

