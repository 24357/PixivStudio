from __future__ import annotations

import json

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .. import gallery_sources
from ..errors import AppError
from ..runtime import db, wallpapers

router = APIRouter(prefix="/api/v1/media", tags=["media"])


class MediaUpdatePayload(BaseModel):
    paths: list[str] = Field(default_factory=list)
    favorite: bool | None = None
    seen: bool | None = None
    hidden: bool | None = None
    tags: list[str] | None = None
    note: str | None = None


class SavedViewPayload(BaseModel):
    name: str
    filters: dict = Field(default_factory=dict)


@router.post("/update")
def update_media(payload: MediaUpdatePayload, gallery: str = ""):
    if not payload.paths:
        raise AppError("没有选择图片", code="invalid_media_paths", status_code=400)
    if len(payload.paths) > 5000:
        raise AppError("一次最多更新 5000 张图片", code="too_many_media", status_code=400)
    items = gallery_sources.service(gallery).update_fields(
        payload.paths,
        favorite=payload.favorite,
        seen=payload.seen,
        hidden=payload.hidden,
        tags=payload.tags,
        note=payload.note,
    )
    if not items:
        raise AppError("图片索引已变化，请刷新后再试", code="missing_index")
    return {"updated": len(items), "items": items}


def _view_payload(row: dict) -> dict:
    try:
        filters = json.loads(str(row.get("filters_json") or "{}"))
    except Exception:
        filters = {}
    if not isinstance(filters, dict):
        filters = {}
    return {
        "id": int(row["id"]),
        "name": str(row.get("name") or ""),
        "filters": filters,
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
    }


@router.get("/views")
def list_media_views():
    return {"views": [_view_payload(row) for row in db.list_saved_views()]}


@router.post("/views")
def create_media_view(payload: SavedViewPayload):
    name = payload.name.strip()
    if not name:
        raise AppError("视图名称不能为空", code="invalid_view", status_code=400)
    if len(name) > 60:
        raise AppError("视图名称不能超过 60 个字符", code="invalid_view", status_code=400)
    encoded = json.dumps(payload.filters, ensure_ascii=False, default=str)
    if len(encoded) > 20000:
        raise AppError("筛选条件过大，无法保存", code="invalid_view", status_code=400)
    row = db.create_saved_view(name, encoded)
    return {"view": _view_payload(row)}


@router.delete("/views/{view_id}")
def delete_media_view(view_id: int):
    if not db.delete_saved_view(view_id):
        raise AppError("视图不存在", code="not_found", status_code=404)
    return {"ok": True}


class DashboardRequest(BaseModel):
    viewed: str = Field(default="", max_length=32768)
    history: list[str] = Field(default_factory=list,max_length=5)
    previews: bool = False


@router.post("/dashboard")
def dashboard(payload: DashboardRequest):
    import os
    root = wallpapers.root()
    key=os.path.normcase(str(root))
    data={**db.dashboard(key,payload.viewed),"online":root.is_dir()}
    if not payload.previews:return data
    from ..runtime import feed
    account,_=feed._current_account(allow_missing=True)
    with db._lock:
        conn=db._conn
        public="root=? AND hidden=0 AND x_restrict=0"
        downloads=conn.execute("SELECT work_id FROM library WHERE x_restrict=0 ORDER BY completed_at DESC LIMIT 5").fetchall()
        paths=[]
        for work in downloads:
            row=conn.execute("SELECT path FROM wallpaper_index WHERE "+public+" AND work_id=? LIMIT 1",(key,work[0])).fetchone()
            if row:paths.append(row[0])
        data["downloads"]=paths
        data["viewed_paths"]=[path for path in payload.history if conn.execute(
            "SELECT 1 FROM wallpaper_index WHERE "+public+" AND path=?",(key,path)).fetchone()]
        data["indexed"]=[] if paths else [r[0] for r in conn.execute(
            "SELECT path FROM wallpaper_index WHERE "+public+" ORDER BY updated_at DESC LIMIT 5",(key,))]
    if account:
        ignored=set(db.get_cache(f"feed.ignored.{account}") or [])
        data["feed_cards"]=[dict(title=i["title"],url=i["thumb_url"]) for i in db.list_feed_items(account,50)
            if not i["x_restrict"] and i["work_id"] not in ignored and i["thumb_url"]][:5]
    return data


class GalleryLayout(BaseModel):
    size: int = Field(220, ge=180, le=360)
    masonry: bool = False
    left: bool = True
    right: bool = True
    images: bool = False


@router.post("/layout")
def save_layout(payload: GalleryLayout):
    db.set_cache("gallery.layout", payload.model_dump())
    return {"saved": True}


class BatchEdit(BaseModel):
    paths: list[str] = Field(default_factory=list, max_length=5000)
    root: str
    field: str = ""
    value: bool | str = False
    token: str = ""


@router.post("/batch")
def batch_media(payload: BatchEdit, gallery: str = ""):
    return gallery_sources.service(gallery).edit_batch(**payload.model_dump())


class ReadingRequest(BaseModel):
    path: str


@router.post("/pages")
def reading_pages(payload: ReadingRequest, gallery: str = ""):
    return {"items": gallery_sources.service(gallery).reading_pages(payload.path)}


class SourceAction(BaseModel):
    action: str
    id: str = ""


@router.get("/sources")
def list_sources():
    return {"sources":gallery_sources.sources()}


@router.post("/sources")
def edit_source(payload: SourceAction):
    path = ""
    if payload.action == "add":
        from .system import select_folder
        path = select_folder({"gallery": True})["path"]
        if not path:
            return list_sources()
    rows = gallery_sources.change(payload.action,payload.id,path)
    return {"sources":rows,"added":rows[-1]["id"] if path else ""}


class DuplicateRequest(BaseModel):
    token: str = ""
    cancel: bool = False


@router.post("/duplicates")
def find_duplicates(payload: DuplicateRequest, gallery: str = ""):
    from ..duplicates import compare
    return compare(gallery_sources.service(gallery),payload.token,payload.cancel)


@router.post("/backup/export")
def export_backup():
    from .system import select_folder
    from ..user_backup import save_export
    folder = select_folder({"backup":True})["path"]
    return {"path":save_export(db,folder) if folder else ""}


class RestoreRequest(BaseModel):
    text: str = Field(max_length=67108864)
    mapping: dict[str,str] = Field(default_factory=dict)
    apply: bool = False


@router.post("/backup/restore")
def restore_backup(payload: RestoreRequest):
    from .settings import _settings_lock
    from ..user_backup import restore
    with _settings_lock:
        result=restore(db,payload.text,[wallpapers.root(),*[r["path"] for r in gallery_sources.rows()]],
                       payload.mapping,payload.apply)
    if payload.apply:
        gallery_sources.reset_indexes()
    return result


@router.post("/health")
def gallery_health():
    from ..patrol import inspect
    return inspect()


class PatrolSettings(BaseModel):
    days: int=Field(ge=0,le=30)
    threshold: int=Field(ge=1,le=1048576)


@router.get("/patrol")
def patrol_state():
    from ..patrol import status
    return status()


@router.post("/patrol")
def patrol_save(payload: PatrolSettings):
    from ..patrol import configure
    return configure(payload.model_dump())


@router.get("/folders")
def index_folders(gallery:str=""):
    import os
    root=os.path.normcase(str(gallery_sources.service(gallery).root().resolve()))
    with db._lock:
        return [r[0] or "." for r in db._conn.execute(
            "SELECT DISTINCT folder FROM wallpaper_index WHERE root=? AND hidden=0 ORDER BY folder COLLATE NOCASE",(root,))]
