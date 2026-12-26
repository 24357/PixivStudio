from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from ..runtime import db, wallpapers
from ..timeutil import local_datetime_text, local_date

router = APIRouter(prefix="/api/v1/ugoira", tags=["ugoira"])


def _ugoira_payload(item: dict) -> dict:
    folder = str(item.get("folder") or "")
    date_utc = str(item.get("date_utc") or "")
    payload = {
        **item,
        "date_local": local_date(date_utc) if date_utc else "",
        "datetime_local": local_datetime_text(date_utc) if date_utc else "",
        "folder_exists": bool(folder and Path(folder).is_dir()),
        "work_url": f"https://www.pixiv.net/artworks/{item.get('work_id')}",
    }
    payload.update(wallpapers.ugoira_urls(item))
    return payload


@router.get("/library")
def list_ugoira_library():
    items = [_ugoira_payload(item) for item in db.list_library("ugoira")]
    return {"items": items}
