from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from .. import gallery_sources
from ..runtime import db, wallpapers

router = APIRouter(prefix="/api/v1/wallpaper", tags=["wallpaper"])


@router.get("/overview")
def wallpaper_overview(refresh: bool = False, gallery: str = ""):
    return {**gallery_sources.service(gallery).overview(force=refresh), "layout": db.get_cache("gallery.layout")}


@router.get("/candidates")
def wallpaper_candidates(
    gallery: str = "",
    refresh: bool = False,
    q: str = "",
    ai: str = "", tag: str = "", download_days:int=0,
    author: str = "",
    date: str = "",
    collection: str = "",
    recommended: bool = False,
    orientation: str = "",
    min_width: int = 0,
    min_height: int = 0,
    source: str = "",
    favorite: bool = False,
    seen: str = "",
    hidden: str = "exclude",
    sort: str = "recommended",
    seed: str = "",
    page: int = 1,
    page_size: int = 60,
):
    return gallery_sources.service(gallery).browse(
        force=refresh,
        q=q, ai=ai, tag=tag,download_days=download_days,
        author=author,
        date=date,
        collection=collection,
        recommended=recommended,
        orientation=orientation,
        min_width=min_width,
        min_height=min_height,
        source=source,
        favorite=favorite,
        seen=seen,
        hidden=hidden,
        sort=sort,
        seed=seed,
        page=page,
        page_size=page_size,
    )


@router.post("/set")
def set_wallpaper(payload: dict[str, Any] = Body(...)):
    path = str(payload.get("path") or "").strip()
    style = str(payload.get("style") or "fill").strip()
    with rotation.lock:
        rotation.guard()
        if rotation.original:
            raise AppError("请先停止轮换并恢复原背景",code="rotation_active")
        return wallpapers.set_desktop_wallpaper(path, style)


@router.post("/cancel")
def cancel_scan(gallery: str = ""):
    return gallery_sources.service(gallery).cancel_scan()


from typing import Literal
from fastapi import Request
from pydantic import BaseModel,Field
from ..runtime import rotation
from ..errors import AppError


class RotationRequest(BaseModel):
    action: Literal["preview","start","next","pause","restore","present","end_present","lock"]
    view: int = 0
    interval: int = Field(default=15,ge=1,le=1440)
    style: Literal["fit","fill"]="fill"
    randomize: bool=False
    styles: dict[str,Literal["fill","fit"]] | None=None
    restore_exit: bool=True
    sources: dict[str,int] | None=None
    session_guard: bool=True


@router.get("/rotation")
def rotation_status():
    with rotation.lock:
        return {**rotation.status(),"devices":rotation.monitors()}


@router.post("/rotation")
def control_rotation(payload:RotationRequest,request:Request):
    if request.headers.get("origin")!=str(request.base_url).rstrip("/"):
        raise AppError("请从本机应用中操作",code="origin")
    try:
        if payload.action=="preview":
            return rotation.propose(payload.view,payload.randomize,payload.interval,payload.style,payload.styles,payload.restore_exit,payload.sources,payload.session_guard)
        return rotation.execute(payload.action)
    except OSError as e:
        raise AppError("Windows 未能更改壁纸，请检查显示器或系统设置",code="desktop") from e
