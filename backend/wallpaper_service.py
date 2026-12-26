from __future__ import annotations

import csv
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import logging
import mimetypes
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from PIL import Image, ImageOps

from .config import IMAGE_CACHE_DIR, load_settings
from .errors import AppError
from .timeutil import local_date

logger = logging.getLogger(__name__)

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
WALLPAPER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

MAX_SCAN = 150000
MAX_PAGE_SIZE = 200
DEFAULT_PAGE_SIZE = 60
MAX_COLLECTION_FACETS = 2000
INDEX_TTL = 60.0
METADATA_DIR = "_metadata"

WALLPAPER_STYLES: dict[str, tuple[str, str, str]] = {
    "fill": ("10", "0", "填充（裁剪铺满）"),
    "fit": ("6", "0", "完整显示（留边）"),
    "stretch": ("2", "0", "拉伸铺满"),
    "center": ("0", "0", "居中"),
    "tile": ("0", "1", "平铺"),
    "span": ("22", "0", "跨显示器"),
}

_AUTHOR_FOLDER_RE = re.compile(r"^(\d+)_(.+)$")
_PIXIV_AUTHOR_FOLDER_RE = re.compile(r"^pixiv_(\d+)$", re.IGNORECASE)
_OLD_COLLECTION_RE = re.compile(r"^\d+_(\d{4}-\d{2}-\d{2})_(.+)_(\d+)$")
_NEW_COLLECTION_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})_(.+)_(\d+)$")
_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_IMAGE_WORK_ID_RE = re.compile(r"^(\d+)[-_]")

_INDEX_COMPARE_FIELDS = (
    "folder",
    "file_name",
    "source",
    "work_id",
    "title",
    "author_id",
    "author_name",
    "author_key",
    "date_local",
    "x_restrict",
    "width",
    "height",
    "bytes",
)


def _desktop_size() -> dict[str, Any]:
    width = 1920
    height = 1080
    try:
        import ctypes

        user32 = ctypes.windll.user32
        candidate_width = int(user32.GetSystemMetrics(0))
        candidate_height = int(user32.GetSystemMetrics(1))
        if candidate_width > 0 and candidate_height > 0:
            width, height = candidate_width, candidate_height
    except Exception:
        pass
    return {
        "width": width,
        "height": height,
        "aspect_ratio": round(width / height, 6),
        "aspect_label": f"{width / height:.4g}:1" if height else "",
    }


def _relative_to_root(path: Path, root: Path) -> str | None:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return None


def _path_key(path: Path | str) -> str:
    return os.path.normcase(str(Path(path).resolve()))


def _folder_info(name: str) -> dict[str, Any]:
    raw = (name or "").strip()
    for pattern in (_OLD_COLLECTION_RE, _NEW_COLLECTION_RE):
        match = pattern.match(raw)
        if match:
            date_value, title, work_id = match.groups()
            return {
                "title": title.strip(),
                "date_local": date_value,
                "work_id": int(work_id),
            }
    date_match = _DATE_RE.search(raw)
    return {
        "title": raw,
        "date_local": date_match.group(1) if date_match else "",
        "work_id": 0,
    }


def _image_work_id(name: str) -> int:
    match = _IMAGE_WORK_ID_RE.match(name or "")
    return int(match.group(1)) if match else 0


def _author_from_parts(parts: Iterable[str]) -> tuple[int, str]:
    for part in reversed(tuple(parts)):
        match = _AUTHOR_FOLDER_RE.match(part)
        if match:
            return int(match.group(1)), match.group(2)
        match = _PIXIV_AUTHOR_FOLDER_RE.match(part)
        if match:
            return int(match.group(1)), ""
    return 0, ""


def _metadata_date(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if "T" in text and (
        text.endswith("Z") or re.search(r"[+-]\d{2}:\d{2}$", text)
    ):
        try:
            return local_date(text)
        except Exception:
            pass
    match = _DATE_RE.match(text)
    if match:
        return match.group(1)
    try:
        return local_date(text)
    except Exception:
        return ""


def _resolve_root_path(relative: str, root: Path | None = None) -> tuple[Path, Path, str]:
    root_path = (root or Path(load_settings().get("library_root") or "")).resolve()
    value = str(relative or "").strip()
    if not value:
        raise AppError("没有选择图片", code="invalid_wallpaper", status_code=400)
    candidate = Path(value)
    if candidate.is_absolute():
        raise AppError("壁纸路径必须是本地作品库内的路径", code="invalid_wallpaper", status_code=400)
    target = (root_path / candidate).resolve()
    if target != root_path and root_path not in target.parents:
        raise AppError("壁纸路径不在本地作品库内", code="invalid_wallpaper", status_code=400)
    if not target.is_file():
        raise AppError("图片不存在或已经被移动", code="not_found", status_code=404)
    if target.suffix.lower() not in IMAGE_SUFFIXES:
        raise AppError("不支持这种图片格式", code="invalid_wallpaper", status_code=400)
    return root_path, target, value


def validate_wallpaper_path(value: Any, root: Path | None = None) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    _, target, _ = _resolve_root_path(text, root)
    return (
        _relative_to_root(target, root or Path(load_settings().get("library_root") or ""))
        or ""
    )


def _suitability(
    width: int, height: int, screen_width: int, screen_height: int
) -> dict[str, Any]:
    if width <= 0 or height <= 0:
        return {
            "code": "invalid",
            "label": "无法读取尺寸",
            "recommended": False,
            "recommended_style": "fill",
        }
    screen_ratio = screen_width / screen_height if screen_height else 16 / 9
    image_ratio = width / height
    delta = abs(image_ratio / screen_ratio - 1)
    enough = width >= screen_width and height >= screen_height
    cover_scale = max(screen_width / width, screen_height / height)
    fit_scale = min(screen_width / width, screen_height / height)
    if delta <= 0.025 and enough:
        code, label, recommended, style = "perfect", "尺寸与比例都匹配", True, "fill"
    elif delta <= 0.025 and cover_scale <= 1.5:
        code, label, recommended, style = (
            "same_aspect",
            "比例匹配，会放大到桌面",
            True,
            "fill",
        )
    elif delta <= 0.025:
        code, label, recommended, style = (
            "low_res",
            "比例匹配，但分辨率明显不足",
            False,
            "fit",
        )
    elif delta <= 0.35 and cover_scale <= 1.6:
        code, label, recommended, style = (
            "crop",
            "可裁剪铺满（会放大）" if cover_scale > 1.0 else "可裁剪铺满（不拉伸）",
            True,
            "fill",
        )
    elif delta <= 0.35:
        code, label, recommended, style = (
            "upscale",
            "比例接近，但分辨率明显不足",
            False,
            "fit",
        )
    else:
        code, label, recommended, style = (
            "stretch",
            "比例差距较大，不适合拉伸",
            False,
            "fit",
        )
    return {
        "code": code,
        "label": label,
        "recommended": recommended,
        "recommended_style": style,
        "aspect_delta": round(delta, 4),
        "cover_scale": round(cover_scale, 3),
        "fit_scale": round(fit_scale, 3),
        "will_crop": delta > 0.025,
        "needs_upscale": cover_scale > 1.0,
        "will_distort_if_stretched": delta > 0.025,
    }


def _image_url(relative: str, max_size: int | None = None) -> str:
    from urllib.parse import quote

    value = f"/api/v1/library/image?path={quote(relative)}"
    if max_size:
        value += f"&max_size={max_size}"
    return value


def _search_text(item: IndexedImage) -> str:
    parts = [
        str(item.title or ""),
        str(item.author_name or ""),
        str(item.folder or ""),
        str(item.file_name or ""),
        str(item.date_local or ""),
    ]
    work_id = int(item.work_id or 0)
    if work_id:
        parts.append(str(work_id))
    author_id = int(item.author_id or 0)
    if author_id:
        parts.append(str(author_id))
    parts.extend(str(tag) for tag in (item.tags or []))
    parts.append(str(item.note or ""))
    return " ".join(parts).casefold()



@dataclass(slots=True,eq=False)
class IndexedImage:
    """Fixed fields avoid a separate hash table per indexed image."""
    path: str
    source: str
    file_name: str
    folder: str
    work_id: int
    title: str
    author_id: int
    author_name: str
    author_key: str
    date_local: str
    x_restrict: int
    width: int
    height: int
    bytes: int
    favorite: bool
    seen: bool
    hidden: bool
    tags: list[str] | tuple
    note: str
    _mtime_ns: int
    _search: str = ""
    suitability: dict = field(default_factory=dict)

    @property
    def collection_key(self):
        return self.folder or "."

    def get(self, key, default=None):
        return getattr(self,key,default)

    def __getitem__(self,key):
        return getattr(self,key)

    def __setitem__(self,key,value):
        setattr(self,key,value)

    def update(self,fields):
        for key,value in fields.items():
            setattr(self,key,value)


class WallpaperService:
    def __init__(self, db: Any, source_root: Path | None = None, gallery: str = "") -> None:
        self.source_root = source_root
        self.gallery = gallery
        self.db = db
        self._lock = threading.RLock()
        self._items: list[IndexedImage] = []
        self._undo = None
        self._root_key = ""
        self._cancel = threading.Event()
        self._running_scan = False
        self._page_cache = None
        self._scan_time = 0.0
        self._unreadable = 0
        self._desktop_key: tuple[int, int] | None = None
        self._suitability_ready = False
        self._scanning = False

    # ------------------------------------------------------------------ paths

    def root(self) -> Path:
        return self.source_root or Path(str(load_settings().get("library_root") or "")).resolve()

    def relative_path(self, path: Path) -> str | None:
        return _relative_to_root(path, self.root())

    def resolve_path(self, relative: str) -> tuple[Path, Path, str]:
        return _resolve_root_path(relative,self.source_root)

    @staticmethod
    def _cache_key(root_key: str) -> str:
        return "wallpaper.index.scan:" + root_key

    def _scan_time_text(self) -> str:
        if not self._scan_time:
            return ""
        try:
            return datetime.fromtimestamp(self._scan_time).astimezone().isoformat(
                timespec="seconds"
            )
        except Exception:
            return ""

    # --------------------------------------------------------------- index db

    def _decorate(self, row: dict[str, Any], pool=None) -> IndexedImage:
        raw = row.get("tags_json")
        tags = ()
        if raw and raw != "[]":
            try:
                decoded = json.loads(raw)
                if isinstance(decoded,list):
                    tags = [str(tag).strip() for tag in decoded if str(tag).strip()]
            except (ValueError,TypeError):
                pass
        if pool is not None and len(pool)<16000:
            for key in ("folder","source","title","author_name","author_key","date_local"):
                value=row.get(key)
                if value:
                    row[key]=pool.setdefault(value,value)
        item = IndexedImage(
            row.get("path") or "", row.get("source") or "download_root",
            row.get("file_name") or "", row.get("folder") or "",
            int(row.get("work_id") or 0), row.get("title") or "",
            int(row.get("author_id") or 0), row.get("author_name") or "",
            row.get("author_key") or "unknown", row.get("date_local") or "",
            int(row.get("x_restrict") or 0), int(row.get("width") or 0),
            int(row.get("height") or 0), int(row.get("bytes") or 0),
            bool(row.get("favorite")), bool(row.get("seen")), bool(row.get("hidden")),
            tags, row.get("note") or "", int(row.get("mtime_ns") or 0))
        item._search = _search_text(item)
        return item

    def _url(self, path: str, size: int | None = None) -> str:
        return _image_url(path, size) + ("&gallery=" + self.gallery if self.gallery else "")

    def _public_item(self, item: IndexedImage) -> dict[str, Any]:
        result = {key: getattr(item,key) for key in IndexedImage.__slots__ if not key.startswith("_")}
        result["collection_key"] = item.collection_key
        result["tags"] = list(item.tags)
        result["url"] = self._url(item["path"])
        result["thumb_url"] = self._url(item["path"],420)
        result["suitability"] = dict(item.get("suitability", {}))
        return result

    def _library_maps(self) -> tuple[dict[str, dict[str, Any]], set[str]]:
        library_by_folder: dict[str, dict[str, Any]] = {}
        ugoira_folders: set[str] = set()
        for work in self.db.list_library():
            folder_value = str(work.get("folder") or "").strip()
            if not folder_value:
                continue
            try:
                folder_key = _path_key(folder_value)
            except OSError:
                continue
            if str(work.get("kind") or "illust") == "ugoira":
                ugoira_folders.add(folder_key)
            else:
                library_by_folder[folder_key] = work
        return library_by_folder, ugoira_folders

    def _discover_metadata(self, root: Path) -> dict[str, Any]:
        works: dict[int, dict[str, Any]] = {}
        folder_works: dict[str, dict[str, Any]] = {}
        manifest: dict[str, dict[str, Any]] = {}
        try:
            for dirpath, dirnames, _ in os.walk(root):
                if self._cancel.is_set(): break
                current = Path(dirpath)
                if current.name == METADATA_DIR:
                    works_path = current / "works.json"
                    if works_path.is_file():
                        try:
                            payload = json.loads(
                                works_path.read_text(encoding="utf-8-sig")
                            )
                        except Exception:
                            payload = []
                        entries = (
                            payload
                            if isinstance(payload, list)
                            else payload.get("works")
                            if isinstance(payload, dict)
                            else []
                        )
                        if isinstance(entries, dict):
                            entries = list(entries.values())
                        if isinstance(entries, list):
                            for entry in entries:
                                if not isinstance(entry, dict):
                                    continue
                                try:
                                    work_id = int(
                                        entry.get("id")
                                        or entry.get("work_id")
                                        or entry.get("illust_id")
                                        or 0
                                    )
                                except (TypeError, ValueError):
                                    continue
                                if not work_id:
                                    continue
                                works[work_id] = {
                                    "title": str(
                                        entry.get("title") or ""
                                    ).strip(),
                                    "date_local": _metadata_date(
                                        entry.get("createDate")
                                        or entry.get("create_date")
                                        or entry.get("date_utc")
                                    ),
                                    "author_id": int(
                                        entry.get("authorId")
                                        or entry.get("author_id")
                                        or entry.get("userId")
                                        or 0
                                    ),
                                    "author_name": str(
                                        entry.get("userName")
                                        or entry.get("author_name")
                                        or entry.get("authorName")
                                        or ""
                                    ).strip(),
                                    "x_restrict": int(
                                        entry.get("xRestrict")
                                        or entry.get("x_restrict")
                                        or 0
                                    ),
                                }
                    folder_path = current / "works_with_folders.json"
                    if folder_path.is_file():
                        try:
                            payload = json.loads(
                                folder_path.read_text(encoding="utf-8-sig")
                            )
                        except Exception:
                            payload = []
                        entries = (
                            payload
                            if isinstance(payload, list)
                            else payload.get("works")
                            if isinstance(payload, dict)
                            else []
                        )
                        if isinstance(entries, dict):
                            entries = list(entries.values())
                        if isinstance(entries, list):
                            for entry in entries:
                                if not isinstance(entry, dict):
                                    continue
                                folder_name = Path(
                                    str(entry.get("folder") or "")
                                ).name
                                if not folder_name:
                                    continue
                                try:
                                    work_id = int(
                                        entry.get("id")
                                        or entry.get("work_id")
                                        or 0
                                    )
                                except (TypeError, ValueError):
                                    continue
                                folder_works[folder_name] = {
                                    "work_id": work_id,
                                    "title": str(entry.get("title") or "").strip(),
                                    "date_local": _metadata_date(
                                        entry.get("local_date")
                                        or entry.get("date_local")
                                        or entry.get("date_utc")
                                    ),
                                    "x_restrict": int(
                                        entry.get("x_restrict")
                                        or entry.get("xRestrict")
                                        or 0
                                    ),
                                }
                    manifest_path = current / "image_manifest.csv"
                    if manifest_path.is_file():
                        try:
                            with manifest_path.open(
                                "r", encoding="utf-8-sig", newline=""
                            ) as handle:
                                for row in csv.DictReader(handle):
                                    name = str(row.get("filename") or "").strip()
                                    if not name:
                                        continue
                                    if str(row.get("ok") or "").strip().lower() in (
                                        "false",
                                        "0",
                                        "no",
                                    ):
                                        continue
                                    try:
                                        width = int(float(row.get("width") or 0))
                                        height = int(float(row.get("height") or 0))
                                        work_id = int(float(row.get("work_id") or 0))
                                        file_bytes = int(float(row.get("bytes") or 0))
                                    except (TypeError, ValueError):
                                        continue
                                    if not width or not height:
                                        continue
                                    manifest[name] = {
                                        "width": width,
                                        "height": height,
                                        "work_id": work_id,
                                        "bytes": file_bytes,
                                    }
                        except OSError:
                            logger.exception("Unable to read wallpaper manifest")
                    dirnames[:] = []
                    continue
                dirnames[:] = sorted(
                    name for name in dirnames if not name.startswith(".")
                )
        except OSError:
            logger.exception("Unable to inspect wallpaper metadata")
        return {
            "works": works,
            "folder_works": folder_works,
            "manifest": manifest,
        }

    @staticmethod
    def _resolve_dimensions(
        path: Path, stat: os.stat_result, manifest: dict[str, Any] | None
    ) -> tuple[int, int]:
        if manifest:
            manifest_width = int(manifest.get("width") or 0)
            manifest_height = int(manifest.get("height") or 0)
            manifest_bytes = int(manifest.get("bytes") or 0)
            if (
                manifest_width > 0
                and manifest_height > 0
                and (not manifest_bytes or manifest_bytes == int(stat.st_size))
            ):
                return manifest_width, manifest_height
        try:
            with Image.open(path) as image:
                width, height = image.size
                return int(width), int(height)
        except Exception:
            return 0, 0

    @staticmethod
    def _row_matches(old_item: IndexedImage, row: dict[str, Any]) -> bool:
        for field in _INDEX_COMPARE_FIELDS:
            if old_item.get(field) != row.get(field):
                return False
        return int(old_item.get("_mtime_ns") or 0) == int(row.get("mtime_ns") or 0)

    def cancel_scan(self):
        if self._running_scan:
            self._cancel.set()
        return {"cancelled":self._running_scan}

    def _scan(self, root: Path, root_key: str) -> None:
        self._cancel.clear()
        self._running_scan=True
        try:
            with ThreadPoolExecutor(max_workers=8,thread_name_prefix="image-size") as readers:
                self._scan_files(root,root_key,readers)
        finally:
            self._running_scan=False
        if self._cancel.is_set():
            raise AppError("扫描已取消，未替换现有索引",code="cancelled")

    def _image_folders(self, root, excluded):
        # DirEntry retains the Windows directory metadata; do not stat each file twice.
        stack = [root]
        while stack and not self._cancel.is_set():
            current = stack.pop()
            resolved = current.resolve()
            key = os.path.normcase(str(resolved))
            if key in excluded or not resolved.is_relative_to(root):
                continue
            files, dirs = [], []
            with os.scandir(current) as entries:
                for entry in entries:
                    if self._cancel.is_set():
                        return
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if (not entry.name.startswith(".") and entry.name!=METADATA_DIR
                                and not getattr(entry,"is_junction",lambda:False)()):
                            dirs.append(entry.name)
                    elif entry.is_file(follow_symlinks=False):
                        name=entry.name.lower()
                        if not name.endswith("_ugoira.webp") and os.path.splitext(name)[1] in IMAGE_SUFFIXES:
                            files.append(entry)
            stack.extend(current/name for name in sorted(dirs,reverse=True))
            if files:
                files.sort(key=lambda entry:entry.name)
                yield current,key,resolved.relative_to(root).as_posix(),files

    def _sized_entries(self, files, folder, manifests, existing, readers):
        # Only pending probes use worker threads. Merge in deterministic path order.
        for start in range(0,len(files),128):
            if self._cancel.is_set():
                return
            batch = []
            for entry in files[start:start+128]:
                name=entry.name
                relative=f"{folder}/{name}" if folder else name
                stat=entry.stat(follow_symlinks=False)
                old=existing.get(relative)
                manifest=manifests.get(name)
                if old is not None and old._mtime_ns==stat.st_mtime_ns and old.bytes==stat.st_size:
                    probe=None
                else:
                    probe=readers.submit(self._resolve_dimensions,Path(entry.path),stat,manifest)
                batch.append((name,relative,stat,manifest,old,probe))
            for name,relative,stat,manifest,old,probe in batch:
                if self._cancel.is_set():
                    for *_,pending in batch:
                        if pending is not None:
                            pending.cancel()
                    return
                width,height=probe.result() if probe is not None else (old.width,old.height)
                yield name,relative,stat,manifest,old,width,height

    def _scan_files(self, root: Path, root_key: str, readers) -> None:
        try:
            metadata = self._discover_metadata(root)
            library_by_folder, ugoira_folders = self._library_maps()
            existing_by_path = {item.path: item for item in self._items}
            new_items, changed = [], []
            pool = {}
            unreadable = 0
            for current,current_key,folder_rel,files in self._image_folders(root.resolve(),ugoira_folders):
                parts = tuple(Path(folder_rel).parts) if folder_rel else ()
                folder_info = _folder_info(current.name if folder_rel else root.name)
                author_ancestor_id, author_ancestor_name = _author_from_parts(
                    parts[:-1] if parts else ()
                )
                library_work = library_by_folder.get(current_key)
                folder_meta = (
                    metadata["folder_works"].get(current.name) if folder_rel else None
                )
                sized=self._sized_entries(files,folder_rel,metadata["manifest"],existing_by_path,readers)
                for name,relative,stat,manifest,old,width,height in sized:
                    if self._cancel.is_set():
                        return
                    existing_by_path.pop(relative,None)
                    if not width or not height:
                        unreadable += 1
                        if old is not None:
                            new_items.append(old)
                        if len(new_items)>=MAX_SCAN:
                            break
                        continue
                    file_work_id = _image_work_id(name)
                    if library_work:
                        work_id = int(library_work.get("work_id") or 0)
                    elif manifest and int(manifest.get("work_id") or 0):
                        work_id = int(manifest["work_id"])
                    elif folder_meta and int(folder_meta.get("work_id") or 0):
                        work_id = int(folder_meta["work_id"])
                    elif folder_info["work_id"]:
                        work_id = int(folder_info["work_id"])
                    else:
                        work_id = file_work_id
                    work_meta = metadata["works"].get(work_id) or {}
                    if library_work:
                        source = "library"
                        title = str(library_work.get("title") or "")
                        date_utc = str(library_work.get("date_utc") or "")
                        date_value = local_date(date_utc) if date_utc else ""
                        author_id = int(library_work.get("author_id") or 0)
                        author_name = str(library_work.get("author_name") or "")
                        x_restrict = int(library_work.get("x_restrict") or 0)
                    else:
                        source = "download_root"
                        title = ""
                        date_value = ""
                        author_id = author_ancestor_id
                        author_name = author_ancestor_name
                        x_restrict = 0
                    if source == "download_root":
                        if work_meta:
                            title = str(work_meta.get("title") or title)
                            date_value = str(work_meta.get("date_local") or date_value)
                            author_name = str(
                                work_meta.get("author_name") or author_name
                            )
                            author_id = int(work_meta.get("author_id") or author_id)
                            x_restrict = int(
                                work_meta.get("x_restrict") or x_restrict
                            )
                        if folder_meta:
                            title = title or str(folder_meta.get("title") or "")
                            date_value = date_value or str(
                                folder_meta.get("date_local") or ""
                            )
                            x_restrict = x_restrict or int(
                                folder_meta.get("x_restrict") or 0
                            )
                        title = title or str(folder_info.get("title") or "")
                        date_value = date_value or str(
                            folder_info.get("date_local") or ""
                        )
                    title = title or (current.name if folder_rel else root.name)
                    if author_id > 0:
                        author_key = f"id:{author_id}"
                    elif author_name:
                        author_key = f"name:{author_name}"
                    else:
                        author_key = "unknown"
                    row = {
                        "root": root_key,
                        "path": relative,
                        "folder": folder_rel,
                        "file_name": name,
                        "source": source,
                        "work_id": work_id,
                        "title": title,
                        "author_id": author_id,
                        "author_name": author_name,
                        "author_key": author_key,
                        "date_local": date_value,
                        "x_restrict": x_restrict,
                        "width": width,
                        "height": height,
                        "bytes": int(stat.st_size),
                        "mtime_ns": int(stat.st_mtime_ns),
                    }
                    if old is not None and self._row_matches(old,row):
                        new_items.append(old)
                    else:
                        item=self._decorate(row,pool)
                        if old is not None:
                            for key in ("favorite","seen","hidden","tags","note"):
                                item[key]=old[key]
                            item._search=_search_text(item)
                        new_items.append(item)
                        changed.append(item)
                    if len(new_items)>=MAX_SCAN:
                        break
                if len(new_items)>=MAX_SCAN:
                    break
            deletes=[] if len(new_items)>=MAX_SCAN else list(existing_by_path)
            # Generate database parameters lazily, without retaining a second full index.
            upserts = (dict(root=root_key,path=item.path,mtime_ns=item._mtime_ns,
                            **{k:getattr(item,k) for k in _INDEX_COMPARE_FIELDS}) for item in changed)
            if self._cancel.is_set(): return
            self._running_scan=False
            if not root.is_dir():
                raise OSError("Gallery unavailable during scan")
            scanned_at = time.time()
            self.db.commit_wallpaper_scan(root_key, upserts, deletes, self._cache_key(root_key),
                {"scanned_at": scanned_at, "total": len(new_items), "unreadable": unreadable})
            self._page_cache=None
            self._items = new_items
            self._unreadable = unreadable
            self._suitability_ready = False
            self._scan_time = scanned_at
        except Exception as exc:
            logger.warning("Image scan aborted (%s)",type(exc).__name__)
            raise AppError("扫描失败，已保留原索引与标注。请检查目录连接、权限和可用空间后重试。",
                           code="scan_failed",status_code=503) from exc

    def _ensure_ready(self, force: bool = False) -> tuple[list[IndexedImage], dict[str, Any]]:
        root_value = str(self.source_root or load_settings().get("library_root") or "").strip()
        if not root_value:
            self._items = []
            self._root_key = ""
            self._scan_time = 0.0
            self._unreadable = 0
            self._suitability_ready = False
            return self._items, _desktop_size()
        root = Path(root_value).resolve()
        if not root.is_dir():
            self._items = []
            self._root_key = ""
            self._scan_time = 0.0
            self._unreadable = 0
            self._suitability_ready = False
            return self._items, _desktop_size()
        root_key = os.path.normcase(str(root))
        if root_key != self._root_key:
            self._page_cache=None
            self._root_key = root_key
            self._items = []
            self._scan_time = 0.0
            self._unreadable = 0
            self._suitability_ready = False
            try:
                pool = {}
                self._items = self.db.load_wallpaper_items(root_key, lambda row: self._decorate(row,pool))
            except Exception as exc:
                self._root_key = ""
                raise AppError("读取索引失败，已保留原数据库，请重试。",code="index_read") from exc
            try:
                cache = self.db.get_cache(self._cache_key(root_key))
            except Exception:
                cache = None
            if isinstance(cache, dict):
                try:
                    self._unreadable = int(cache.get("unreadable") or 0)
                    self._scan_time = float(cache.get("scanned_at") or 0)
                except (TypeError, ValueError):
                    self._scan_time = 0.0
                    self._unreadable = 0
        now = time.time()
        if force or self._scan_time <= 0:
            self._scan(root, root_key)
        elif now - self._scan_time >= INDEX_TTL and not self._scanning:
            self._schedule_background_scan(root, root_key)
        desktop = _desktop_size()
        self._ensure_suitability(desktop)
        return self._items, desktop

    def _schedule_background_scan(self, root: Path, root_key: str) -> None:
        if self._scanning:
            return
        self._scanning = True

        def run() -> None:
            try:
                with self._lock:
                    current = self.root()
                    if os.path.normcase(str(current)) != root_key:
                        return
                    self._scan(root, root_key)
            except Exception:  # noqa: BLE001
                logger.exception("Background wallpaper index refresh failed")
            finally:
                with self._lock:
                    self._scanning = False

        threading.Thread(
            target=run,
            name="pixiv-wallpaper-index",
            daemon=True,
        ).start()

    def _ensure_suitability(self, desktop: dict[str, Any]) -> None:
        key = (int(desktop["width"]), int(desktop["height"]))
        if self._suitability_ready and self._desktop_key == key:
            return
        sizes = {}
        for item in self._items:
            size = (item.width, item.height)
            value = sizes.get(size)
            if value is None:
                value = _suitability(*size, *key)
                if len(sizes)<4096:
                    sizes[size] = value
            item.suitability = value
        self._page_cache=None
        self._desktop_key = key
        self._suitability_ready = True

    # ---------------------------------------------------------------- querying

    @staticmethod
    def _base_items(
        items: list[IndexedImage],
        *,
        query: str,
        recommended: bool,
        orientation: str,
        min_width: int,
        min_height: int,
        source: str,
        favorite: bool = False,
        seen: str = "",
        hidden: str = "exclude",
    ) -> list[IndexedImage]:
        tokens = [token for token in str(query or "").casefold().split() if token]
        result: list[IndexedImage] = []
        for item in items:
            if tokens:
                haystack = str(item._search or "")
                if not all(token in haystack for token in tokens):
                    continue
            if recommended and not bool(item.suitability.get("recommended")):
                continue
            width = int(item.width or 0)
            height = int(item.height or 0)
            if orientation == "landscape" and not width > height:
                continue
            if orientation == "portrait" and not height > width:
                continue
            if orientation == "square" and width != height:
                continue
            if min_width and width < min_width:
                continue
            if min_height and height < min_height:
                continue
            if source and item.source != source:
                continue
            if favorite and not bool(item.favorite):
                continue
            if seen == "seen" and not bool(item.seen):
                continue
            if seen == "unseen" and bool(item.seen):
                continue
            if hidden == "exclude" and bool(item.hidden):
                continue
            if hidden == "only" and not bool(item.hidden):
                continue
            result.append(item)
        return result

    @staticmethod
    def _sort_items(
        items: list[IndexedImage], sort: str, seed: str
    ) -> list[IndexedImage]:
        if sort == "newest":
            return sorted(
                items,
                key=lambda item: (
                    bool(item.date_local),
                    item.date_local or "",
                    item.path or "",
                ),
                reverse=True,
            )
        if sort == "oldest":
            return sorted(
                items,
                key=lambda item: (
                    not bool(item.date_local),
                    item.date_local or "",
                    item.path or "",
                ),
            )
        if sort == "resolution":
            return sorted(
                items,
                key=lambda item: (
                    int(item.width or 0) * int(item.height or 0),
                    int(item.bytes or 0),
                ),
                reverse=True,
            )
        if sort == "random":
            return sorted(
                items,
                key=lambda item: hashlib.sha1(
                    f"{seed}:{item.get('path') or ''}".encode("utf-8")
                ).hexdigest(),
            )
        return sorted(
            items,
            key=lambda item: (
                not bool(item.suitability.get("recommended")),
                0
                if item.suitability.get("code") == "perfect"
                else 1
                if item.suitability.get("code") == "crop"
                else 2
                if item.suitability.get("code") == "same_aspect"
                else 3,
                -int(item.bytes or 0),
            ),
        )

    @staticmethod
    def _author_facets(items: list[IndexedImage]) -> list[dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for item in items:
            key = str(item.author_key or "unknown")
            group = groups.get(key)
            if group is None:
                group = {
                    "key": key,
                    "id": int(item.author_id or 0),
                    "name": str(item.author_name or ""),
                    "images": 0,
                    "folders": set(),
                }
                groups[key] = group
            group["images"] += 1
            group["folders"].add(str(item.collection_key or "."))
        facets = [
            {
                "key": group["key"],
                "id": group["id"],
                "name": group["name"] or "未知作者",
                "images": group["images"],
                "collections": len(group["folders"]),
            }
            for group in groups.values()
        ]
        facets.sort(key=lambda group: (group["name"].casefold(), group["key"]))
        return facets

    @staticmethod
    def _date_facets(items: list[IndexedImage]) -> list[dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for item in items:
            date_value = str(item.date_local or "")
            if not date_value:
                continue
            group = groups.get(date_value)
            if group is None:
                group = {"date": date_value, "images": 0, "folders": set()}
                groups[date_value] = group
            group["images"] += 1
            group["folders"].add(str(item.collection_key or "."))
        facets = [
            {
                "date": date_value,
                "images": group["images"],
                "collections": len(group["folders"]),
            }
            for date_value, group in groups.items()
        ]
        facets.sort(key=lambda group: group["date"], reverse=True)
        return facets

    def _collection_facets(
        self, items: list[IndexedImage], sort: str, seed: str
    ) -> list[dict[str, Any]]:
        groups: dict[str, dict[str, Any]] = {}
        for item in items:
            key = str(item.collection_key or ".")
            group = groups.get(key)
            if group is None:
                group = {
                    "key": key,
                    "folder": str(item.folder or ""),
                    "title": str(item.title or ""),
                    "work_id": int(item.work_id or 0),
                    "author_id": int(item.author_id or 0),
                    "author_key": str(item.author_key or "unknown"),
                    "author_name": str(item.author_name or ""),
                    "date_local": str(item.date_local or ""),
                    "x_restrict": int(item.x_restrict or 0),
                    "images": 0,
                    "recommended": 0,
                    "cover": item,
                    "max_pixels": 0,
                }
                groups[key] = group
            group["images"] += 1
            if bool(item.suitability.get("recommended")):
                group["recommended"] += 1
            pixels = int(item.width or 0) * int(item.height or 0)
            if pixels > int(group["max_pixels"] or 0):
                group["max_pixels"] = pixels
            cover = group["cover"]
            current_rank = (
                bool(item.suitability.get("recommended")),
                0
                if item.suitability.get("code") == "perfect"
                else 1
                if item.suitability.get("code") == "crop"
                else 2
                if item.suitability.get("code") == "same_aspect"
                else 3,
                int(item.bytes or 0),
            )
            cover_rank = (
                bool(cover.suitability.get("recommended")),
                0
                if cover.suitability.get("code") == "perfect"
                else 1
                if cover.suitability.get("code") == "crop"
                else 2
                if cover.suitability.get("code") == "same_aspect"
                else 3,
                int(cover.bytes or 0),
            )
            if current_rank > cover_rank:
                group["cover"] = item
        facets: list[dict[str, Any]] = []
        for group in groups.values():
            cover = group.pop("cover")
            facets.append(
                {
                    "key": group["key"],
                    "folder": group["folder"],
                    "title": group["title"] or group["folder"] or "未命名合集",
                    "work_id": group["work_id"],
                    "author_id": group["author_id"],
                    "author_key": group["author_key"],
                    "author_name": group["author_name"] or "未知作者",
                    "date_local": group["date_local"],
                    "x_restrict": group["x_restrict"],
                    "images": group["images"],
                    "recommended": group["recommended"],
                    "cover_path": cover.path or "",
                    "cover_thumb_url": self._url(cover["path"],420),
                    "max_pixels": group["max_pixels"],
                }
            )
        if sort == "newest":
            facets.sort(
                key=lambda facet: (
                    bool(facet["date_local"]),
                    facet["date_local"],
                    facet["title"],
                ),
                reverse=True,
            )
        elif sort == "oldest":
            facets.sort(
                key=lambda facet: (
                    not bool(facet["date_local"]),
                    facet["date_local"],
                    facet["title"],
                )
            )
        elif sort == "resolution":
            facets.sort(
                key=lambda facet: (
                    int(facet["max_pixels"] or 0),
                    int(facet["images"] or 0),
                ),
                reverse=True,
            )
        elif sort == "random":
            facets.sort(
                key=lambda facet: hashlib.sha1(
                    f"{seed}:{facet['key']}".encode("utf-8")
                ).hexdigest()
            )
        else:
            facets.sort(
                key=lambda facet: (
                    int(facet["recommended"] or 0),
                    bool(facet["date_local"]),
                    facet["date_local"],
                    facet["title"],
                ),
                reverse=True,
            )
        return facets[:MAX_COLLECTION_FACETS]

    def overview(self, *, force: bool = False) -> dict[str, Any]:
        with self._lock:
            items, desktop = self._ensure_ready(force=force)
            recommended_count = sum(
                1 for item in items if item.suitability.get("recommended")
            )
            return {
                "desktop": desktop,
                "unreadable": self._unreadable,
                "total_count": len(items),
                "recommended_count": recommended_count,
                "authors_count": len(
                    {str(item.author_key or "unknown") for item in items}
                ),
                "dates_count": len(
                    {str(item.date_local or "") for item in items if item.date_local}
                ),
                "collections_count": len(
                    {str(item.collection_key or ".") for item in items}
                ),
                "favorite_count": sum(
                    1 for item in items if item.favorite
                ),
                "seen_count": sum(1 for item in items if item.seen),
                "hidden_count": sum(1 for item in items if item.hidden),
                "scanned_at": self._scan_time_text(),
            }

    def browse(
        self,
        *,
        force: bool = False,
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
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> dict[str, Any]:
        with self._lock:
            items, desktop = self._ensure_ready(force=force)
            cache_key=(self._root_key,self._desktop_key,q,ai,tag,download_days,author,date,collection,recommended,
                       orientation,min_width,min_height,source,favorite,seen,hidden,sort,seed)
            if self._root_key and self._page_cache and cache_key==self._page_cache[0] and not ai and not download_days:
                _,ordered,facets,recommended_count=self._page_cache
            else:
                base = self._base_items(
                    items,
                    query=q,
                    recommended=recommended,
                    orientation=orientation,
                    min_width=max(0, int(min_width or 0)),
                    min_height=max(0, int(min_height or 0)),
                    source=source,
                    favorite=favorite,
                    seen=seen,
                    hidden=hidden if hidden in ("exclude", "include", "only") else "exclude",
                )
                if download_days:
                    if download_days not in (1,7,30,90):
                        raise AppError("不支持的下载时间范围",code="invalid_days")
                    recent=self.db.recent_work_ids(download_days)
                    base=[item for item in base if item.source=="library" and item.work_id in recent]
                if ai in ("ai","human","unknown"):
                    labels = self.db.ai_labels()
                    target = {"ai":2,"human":1,"unknown":0}[ai]
                    base = [i for i in base if labels.get(i["work_id"],0)==target]
                if tag:
                    base = [i for i in base if tag.casefold() in {t.casefold() for t in i["tags"]}]
                authors = self._author_facets(base)
                author_items = [
                    item for item in base if not author or item.author_key == author
                ]
                dates = self._date_facets(author_items)
                date_items = [
                    item
                    for item in author_items
                    if not date or item.date_local == date
                ]
                collections = self._collection_facets(date_items, sort, seed)
                selected = [
                    item
                    for item in date_items
                    if not collection or item.collection_key == collection
                ]
                ordered = self._sort_items(selected, sort, seed)
                recommended_count=sum(1 for i in items if i.suitability.get("recommended"))
                facets=dict(tags=sorted({tag for item in base for tag in item.tags})[:100],
                            authors=authors,dates=dates,collections=collections)
                self._page_cache=(cache_key,ordered,facets,recommended_count)
            size = max(0, min(int(page_size or 0), MAX_PAGE_SIZE))
            page_number = max(1, int(page or 1))
            start = (page_number - 1) * size if size else 0
            page_items = ordered[start : start + size] if size else []
            return {
                "desktop": desktop,
                "items": [self._public_item(item) for item in page_items],
                "total_count": len(items),
                "recommended_count": recommended_count,
                "filtered_count": len(ordered),
                "page": page_number,
                "page_size": size,
                "has_more": bool(size) and start + len(page_items) < len(ordered),
                "scanned_at": self._scan_time_text(),
                "facets": facets,
            }

    def reading_pages(self, path: str) -> list[dict]:
        import re
        with self._lock:
            self._ensure_ready()
            anchor = next((i for i in self._items if i["path"] == path), None)
            if not anchor or not anchor["work_id"] or anchor["hidden"]:
                raise AppError("此图片没有可用的作品页码", code="no_pages")
            pages = [i for i in self._items if i["work_id"] == anchor["work_id"]
                     and i["folder"] == anchor["folder"] and not i["hidden"]
                     and i["x_restrict"] <= anchor["x_restrict"]]
            def order(item):
                return [ (1,int(x)) if x.isdecimal() else (0,x.casefold())
                         for x in re.split(r"(\d+)",item["file_name"]) ]
            return [self._public_item(i) for i in sorted(pages,key=order)]

    def edit_batch(self, paths: list[str], field: str, value: Any, token: str, root: str) -> dict:
        import uuid
        with self._lock:
            self._ensure_ready()
            if not self._root_key or os.path.normcase(str(Path(root).resolve())) != self._root_key:
                raise AppError("图库来源已变更，请刷新图片库", code="root_changed")
            index = {item["path"]: item for item in self._items}
            changes, previous = {}, {}
            if token:
                if not self._undo or self._undo[0:2] != (token, self._root_key):
                    raise AppError("撤销已失效", code="expired")
                _, _, changes, expected = self._undo
                if any(path not in index or any(index[path][k] != v for k,v in fields.items())
                       for path, fields in expected.items()):
                    raise AppError("部分图片已再次编辑，未覆盖新内容", code="conflict")
            else:
                if not 0 < len(paths) <= 5000 or any(path not in index for path in paths):
                    raise AppError("选择已过期或超过 5000 张，请重新选择", code="selection")
                if not (field in ("favorite","hidden","seen") and isinstance(value,bool)
                        or field == "tags" and isinstance(value,str) and 0 < len(value.strip()) <= 32):
                    raise AppError("请输入 1 至 32 字的标签或选择有效操作", code="field")
                for path in set(paths):
                    old = index[path][field]
                    new = value
                    if field == "tags":
                        if value.strip().casefold() in {t.casefold() for t in old}:
                            continue
                        if len(old) >= 20:
                            raise AppError("部分图片已有 20 个标签，未写入任何更改", code="tag_limit")
                        new = [*old, value.strip()]
                    if old != new:
                        previous[path] = {field: old}
                        changes[path] = {field: new}
            if not changes:
                return {"updated":0, "items":[], "undo":""}
            self._page_cache=None
            self.db.apply_gallery_changes(self._root_key, changes)
            for path, fields in changes.items():
                index[path].update(fields)
                index[path]["_search"] = _search_text(index[path])
            undo = "" if token else uuid.uuid4().hex
            self._undo = (undo, self._root_key, previous, changes) if undo else None
            return {"updated":len(changes), "undo":undo,
                    "items":[self._public_item(index[path]) for path in changes]}

    def update_fields(
        self,
        paths: list[str],
        *,
        favorite: bool | None = None,
        seen: bool | None = None,
        hidden: bool | None = None,
        tags: list[str] | None = None,
        note: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            self._ensure_ready()
            root_key = self._root_key
            by_path = {item["path"]: item for item in self._items}
            targets = [path for path in dict.fromkeys(paths) if path in by_path]
            if not targets:
                return []
            fields: dict[str, Any] = {}
            if favorite is not None:
                fields["favorite"] = 1 if favorite else 0
            if seen is not None:
                fields["seen"] = 1 if seen else 0
            if hidden is not None:
                fields["hidden"] = 1 if hidden else 0
            normalized_tags: list[str] | None = None
            if tags is not None:
                normalized_tags = []
                seen_tags: set[str] = set()
                for raw in tags:
                    tag = str(raw or "").strip()[:32]
                    if not tag or tag.casefold() in seen_tags:
                        continue
                    normalized_tags.append(tag)
                    seen_tags.add(tag.casefold())
                    if len(normalized_tags) >= 20:
                        break
                fields["tags_json"] = json.dumps(normalized_tags, ensure_ascii=False)
            normalized_note: str | None = None
            if note is not None:
                normalized_note = str(note)[:500]
                fields["note"] = normalized_note
            if fields:
                self._page_cache=None
                self.db.update_wallpaper_fields(root_key, targets, fields)
            for path in targets:
                item = by_path[path]
                if favorite is not None:
                    item["favorite"] = bool(favorite)
                if seen is not None:
                    item["seen"] = bool(seen)
                if hidden is not None:
                    item["hidden"] = bool(hidden)
                if normalized_tags is not None:
                    item["tags"] = normalized_tags
                if normalized_note is not None:
                    item["note"] = normalized_note
                item["_search"] = _search_text(item)
            return [self._public_item(by_path[path]) for path in targets]

    def search_media(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        with self._lock:
            items, _ = self._ensure_ready()
            base = self._base_items(
                items,
                query=query,
                recommended=False,
                orientation="",
                min_width=0,
                min_height=0,
                source="",
                favorite=False,
                seen="",
                hidden="exclude",
            )
            ordered = self._sort_items(base, "recommended", "")
            return [
                self._public_item(item)
                for item in ordered[: max(1, min(50, int(limit or 8)))]
            ]

    def candidates(self, *, force: bool = False) -> dict[str, Any]:
        """Compatibility wrapper for older callers."""
        return self.browse(force=force, page_size=DEFAULT_PAGE_SIZE)

    # --------------------------------------------------------------- serving

    def serve_image(
        self, relative: str, max_size: int | None = None
    ) -> tuple[Path, str]:
        _, target, _ = self.resolve_path(relative)
        media_type = MEDIA_TYPES.get(target.suffix.lower()) or mimetypes.guess_type(
            target.name
        )[0] or "application/octet-stream"
        if not max_size or max_size <= 0:
            return target, media_type
        try:
            with Image.open(target) as image:
                if getattr(image, "is_animated", False):
                    return target, media_type
                if max(image.size) <= max_size:
                    return target, media_type
        except Exception as exc:
            raise AppError("无法读取图片", code="invalid_wallpaper", status_code=400) from exc
        stat = target.stat()
        digest = hashlib.sha1(
            f"{target}|{stat.st_mtime_ns}|{max_size}".encode("utf-8")
        ).hexdigest()
        cache_dir = IMAGE_CACHE_DIR / "local"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / f"{digest}.webp"
        if not cached.is_file():
            try:
                with Image.open(target) as image:
                    image = ImageOps.exif_transpose(image)
                    if image.mode not in ("RGB", "RGBA"):
                        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
                    image.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
                    temporary = cached.with_name(cached.name + ".tmp")
                    image.save(temporary, format="WEBP", quality=84, method=4)
                    temporary.replace(cached)
            except Exception as exc:
                raise AppError(
                    "无法生成图片缩略图", code="invalid_wallpaper", status_code=400
                ) from exc
        return cached, "image/webp"

    def _wallpaper_file(self, target: Path) -> Path:
        if target.suffix.lower() in WALLPAPER_EXTENSIONS:
            return target
        stat = target.stat()
        digest = hashlib.sha1(f"{target}|{stat.st_mtime_ns}".encode("utf-8")).hexdigest()
        cache_dir = IMAGE_CACHE_DIR / "local"
        cache_dir.mkdir(parents=True, exist_ok=True)
        converted = cache_dir / f"wallpaper-{digest}.png"
        if not converted.is_file():
            try:
                with Image.open(target) as image:
                    image = ImageOps.exif_transpose(image)
                    first = image.convert("RGBA" if "A" in image.getbands() else "RGB")
                    temporary = converted.with_name(converted.name + ".tmp")
                    first.save(temporary, format="PNG")
                    temporary.replace(converted)
            except Exception as exc:
                raise AppError(
                    "无法转换桌面壁纸格式", code="invalid_wallpaper", status_code=400
                ) from exc
        return converted

    def set_desktop_wallpaper(self, relative: str, style: str) -> dict[str, Any]:
        if style not in WALLPAPER_STYLES:
            raise AppError(
                "不支持的桌面壁纸填充方式", code="invalid_wallpaper_style", status_code=400
            )
        _, target, _ = self.resolve_path(relative)
        wallpaper = self._wallpaper_file(target)
        if not wallpaper.is_file():
            raise AppError("壁纸文件不存在", code="not_found", status_code=404)
        try:
            import ctypes
            import winreg

            wallpaper_style, tile_wallpaper, _ = WALLPAPER_STYLES[style]
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Control Panel\Desktop",
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                winreg.SetValueEx(key, "WallpaperStyle", 0, winreg.REG_SZ, wallpaper_style)
                winreg.SetValueEx(key, "TileWallpaper", 0, winreg.REG_SZ, tile_wallpaper)
            user32 = ctypes.windll.user32
            user32.SystemParametersInfoW.argtypes = [
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.c_wchar_p,
                ctypes.c_uint,
            ]
            user32.SystemParametersInfoW.restype = ctypes.c_int
            result = user32.SystemParametersInfoW(0x0014, 0, str(wallpaper), 0x3)
            if not result:
                raise OSError("SystemParametersInfoW returned 0")
        except Exception as exc:
            logger.exception("Unable to set desktop wallpaper")
            raise AppError(
                f"设置桌面壁纸失败：{exc}",
                code="wallpaper_set_failed",
                status_code=500,
            ) from exc
        return {
            "ok": True,
            "style": style,
            "style_label": WALLPAPER_STYLES[style][2],
            "desktop": _desktop_size(),
        }

    def ugoira_urls(self, item: dict[str, Any]) -> dict[str, Any]:
        animation = Path(str(item.get("animation_path") or ""))
        archive = Path(str(item.get("archive_path") or ""))
        animation_relative = self.relative_path(animation)
        archive_relative = self.relative_path(archive)
        return {
            "animation_path": animation_relative,
            "animation_url": (
                f"/api/v1/library/image?path={animation_relative}"
                if animation_relative
                else None
            ),
            "archive_path": archive_relative,
        }
