"""Registered, read-only gallery roots. Metadata remains in the application database."""
from pathlib import Path
from threading import RLock
import uuid
from .runtime import wallpapers, db
from .wallpaper_service import WallpaperService
from .errors import AppError

_lock = RLock()
_services = {}
_key = "gallery.sources"


def rows():
    return db.get_cache(_key) or []


def ensure_separate(path, others):
    root = Path(path).resolve()
    for item in others:
        other = Path(item).resolve()
        if root == other or root in other.parents or other in root.parents:
            raise AppError("目录重复或相互包含，请选择独立目录", code="overlap")


def validate_download(root):
    ensure_separate(root, [r["path"] for r in rows()])


def sources():
    return [{**r,"online":Path(r["path"]).is_dir()} for r in rows()]


def change(action, key="", path=""):
    with _lock:
        data = rows()
        if action == "add":
            root = Path(path).resolve()
            if not path or not root.is_dir() or root.parent == root:
                raise AppError("请选择可用的图片文件夹，不能直接添加整个磁盘", code="invalid_root")
            ensure_separate(root,[wallpapers.root(),*[r["path"] for r in data]])
            data.append(dict(id=uuid.uuid4().hex,path=str(root),paused=False))
        else:
            row = next((r for r in data if r["id"]==key),None)
            if row is None or action not in ("pause","resume","remove"):
                raise AppError("图库来源已变更，请刷新",code="invalid_source")
            if action == "remove":
                data.remove(row)
            else:
                row["paused"] = action=="pause"
            _services.pop(key,None)
        db.set_cache(_key,data)
    return sources()


def service(key=""):
    if not key:
        return wallpapers
    with _lock:
        row = next((r for r in rows() if r["id"]==key),None)
        if not row or row["paused"]:
            raise AppError("来源已暂停或被移除",code="paused")
        root = Path(row["path"])
        if not root.is_dir() or root.resolve()!=root:
            raise AppError("图库来源离线，原索引与标注已保留",code="offline")
        ensure_separate(root,[wallpapers.root()])
        if key not in _services:
            _services[key] = WallpaperService(db,root,key)
        return _services[key]


def reset_indexes():
    with _lock:
        for item in [wallpapers,*_services.values()]:
            with item._lock:
                item._root_key=""


def release_idle():
    """Drop derived rows only. Disk index, annotations and undo metadata survive."""
    with _lock:
        services = [wallpapers, *_services.values()]
    released = 0
    for svc in services:
        if not svc._lock.acquire(blocking=False):
            continue
        try:
            if svc._scanning or svc._running_scan:
                continue
            released += len(svc._items)
            svc._items = []
            svc._root_key = ""
            svc._page_cache = None
            svc._suitability_ready = False
        finally:
            svc._lock.release()
    return released


def search_all(query, limit=8):
    """Interleave matches so a full primary result cannot obscure other indexed roots."""
    import os
    from itertools import zip_longest
    terms=query.casefold().split()[:12]
    if not terms:return []
    cap=max(1,min(50,int(limit)))
    groups=[]
    for key in [""]+[r["id"] for r in rows() if not r["paused"]]:
        try:
            svc=service(key)
            root=svc.root()
            if not root.is_dir():continue
            columns="title || ' ' || author_name || ' ' || path || ' ' || date_local || ' ' || work_id || ' ' || author_id || ' ' || tags_json || ' ' || note"
            predicates=" AND ".join([f"instr(lower({columns}),?)>0"]*len(terms))
            with db._lock:
                matches=db._conn.execute("SELECT * FROM wallpaper_index WHERE root=? AND hidden=0 AND x_restrict=0 AND "+predicates+" ORDER BY path LIMIT ?",
                                         [os.path.normcase(str(root.resolve())),*terms,cap]).fetchall()
            groups.append([dict(svc._public_item(svc._decorate(dict(row))),gallery_id=key,
                                gallery_label=root.name if key else "下载目录") for row in matches])
        except (AppError,OSError):
            continue
    return [i for group in zip_longest(*groups) for i in group if i is not None][:cap]
