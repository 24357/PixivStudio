from __future__ import annotations

import copy
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

APP_NAME = "Pixiv Studio"
APP_ID = "PixivStudio"
APP_VERSION = "1.0.0"


def _resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def _data_dir() -> Path:
    override = os.environ.get("PIXIVSTUDIO_DATA_DIR")
    if override:
        path = Path(override)
    else:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or str(Path.home())
        path = Path(base) / APP_ID
    path.mkdir(parents=True, exist_ok=True)
    return path


RESOURCE_ROOT = _resource_root()
DATA_DIR = _data_dir()
DB_PATH = DATA_DIR / "pixivstudio.db"
SETTINGS_PATH = DATA_DIR / "settings.json"
COOKIE_STORE_PATH = DATA_DIR / "cookies.dat"
LOG_DIR = DATA_DIR / "logs"
CACHE_DIR = DATA_DIR / "cache"
IMAGE_CACHE_DIR = CACHE_DIR / "images"
EDGE_PROFILE_ROOT = DATA_DIR / "edge_profiles"

for _directory in (LOG_DIR, CACHE_DIR, IMAGE_CACHE_DIR, EDGE_PROFILE_ROOT):
    _directory.mkdir(parents=True, exist_ok=True)


def _web_dist() -> Path:
    candidates = (
        RESOURCE_ROOT / "web_dist",
        RESOURCE_ROOT / "frontend" / "dist",
    )
    for candidate in candidates:
        if (candidate / "index.html").exists():
            return candidate
    return candidates[-1]


WEB_DIST = _web_dist()
ASSETS_DIR = RESOURCE_ROOT / "assets"

DEFAULT_LIBRARY_ROOT = str(Path.home() / "Pictures" / "Pixiv Studio")
ALLOWED_THEMES = ("light", "dark", "system")
ALLOWED_FONT_SIZES = ("small", "standard", "large")
ALLOWED_CLOSE_BEHAVIORS = ("ask", "tray", "exit")
ALLOWED_PROXY_MODES = ("auto", "direct", "manual")
MIN_FEED_REFRESH_MINUTES = 15
MAX_FEED_REFRESH_MINUTES = 720
MAX_IMAGE_CONCURRENCY = 32
MAX_PARALLEL_JOBS = 4
PRIVATE_SETTING_KEYS = ("privacy_pin_hash", "privacy_pin_salt")
WORK_TEMPLATE_TOKENS = (
    "date",
    "datetime",
    "title",
    "id",
    "index",
    "author_id",
    "author_name",
    "pages",
    "r18",
)
TOKEN_RE = re.compile(r"\{([^{}]+)\}")

DEFAULT_SETTINGS: dict[str, Any] = {
    "library_root": DEFAULT_LIBRARY_ROOT,
    "author_subfolder": True,
    "work_folder_template": "{date}_{title}_{id}",
    "image_concurrency": 8,
    "max_parallel_jobs": 1,
    "theme": "light",
    "font_size": "standard",
    "r18_blur": False,
    "close_behavior": "ask",
    "notifications_enabled": True,
    "auto_check_updates": True,
    "feed_refresh_minutes": 60,
    "proxy_mode": "auto",
    "proxy_url": "",
    "app_wallpaper": "",
    "sidebar_wallpaper": "",
    "auto_download_enabled": False,
    "auto_download_scope": "all",
    "auto_download_authors": [],
    "auto_download_r18": "all",
    "auto_download_skip_ai": False,
    "auto_download_include_ugoira": False,
    "privacy_lock": False,
    "privacy_pin_hash": "",
    "privacy_pin_salt": "",
    "recent_authors": [],
    "last_author_id": None,
}


def validate_template(template: str) -> str:
    value = (template or "").strip()
    if not value:
        raise ValueError("文件夹模板不能为空")
    if len(value) > 120:
        raise ValueError("文件夹模板不能超过 120 个字符")
    if any(sep in value for sep in ("/", "\\")):
        raise ValueError("文件夹模板不能包含路径分隔符")
    unknown = [token for token in TOKEN_RE.findall(value) if token not in WORK_TEMPLATE_TOKENS]
    if unknown:
        raise ValueError("未知模板变量：" + "、".join("{" + item + "}" for item in unknown))
    return value


def _normalize_recent_authors(value: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    if not isinstance(value, list):
        return result
    seen: set[int] = set()
    for item in value:
        if not isinstance(item, dict):
            continue
        try:
            author_id = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        if author_id in seen:
            continue
        name = str(item.get("name") or author_id).strip()
        result.append({"id": author_id, "name": name})
        seen.add(author_id)
        if len(result) >= 8:
            break
    return result


def _normalize_author_ids(value: Any) -> list[int]:
    result: list[int] = []
    if not isinstance(value, list):
        return result
    seen: set[int] = set()
    for item in value:
        try:
            author_id = int(item)
        except (TypeError, ValueError):
            continue
        if author_id <= 0 or author_id in seen:
            continue
        result.append(author_id)
        seen.add(author_id)
        if len(result) >= 500:
            break
    return result


def public_settings(settings: dict[str, Any]) -> dict[str, Any]:
    result = {
        key: value for key, value in settings.items() if key not in PRIVATE_SETTING_KEYS
    }
    result["privacy_pin_set"] = bool(
        str(settings.get("privacy_pin_hash") or "").strip()
        and str(settings.get("privacy_pin_salt") or "").strip()
    )
    return result


def normalize_settings(raw: Any) -> dict[str, Any]:
    settings = copy.deepcopy(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return settings
    for key in settings:
        if key in raw:
            settings[key] = raw[key]
    try:
        settings["library_root"] = str(Path(str(settings["library_root"])).expanduser())
    except Exception:
        settings["library_root"] = DEFAULT_LIBRARY_ROOT
    settings["author_subfolder"] = bool(settings.get("author_subfolder"))
    try:
        settings["work_folder_template"] = validate_template(
            str(settings.get("work_folder_template") or "")
        )
    except ValueError:
        settings["work_folder_template"] = DEFAULT_SETTINGS["work_folder_template"]
    try:
        concurrency = int(settings.get("image_concurrency", 8))
    except (TypeError, ValueError):
        concurrency = 8
    settings["image_concurrency"] = max(1, min(MAX_IMAGE_CONCURRENCY, concurrency))
    try:
        parallel_jobs = int(settings.get("max_parallel_jobs", 1))
    except (TypeError, ValueError):
        parallel_jobs = 1
    settings["max_parallel_jobs"] = max(1, min(MAX_PARALLEL_JOBS, parallel_jobs))
    if settings.get("theme") not in ALLOWED_THEMES:
        settings["theme"] = "light"
    if settings.get("font_size") not in ALLOWED_FONT_SIZES:
        settings["font_size"] = "standard"
    settings["r18_blur"] = bool(settings.get("r18_blur"))
    if settings.get("close_behavior") not in ALLOWED_CLOSE_BEHAVIORS:
        settings["close_behavior"] = "ask"
    settings["notifications_enabled"] = bool(settings.get("notifications_enabled"))
    settings["auto_check_updates"] = bool(settings.get("auto_check_updates", True))
    try:
        feed_minutes = int(settings.get("feed_refresh_minutes", 60))
    except (TypeError, ValueError):
        feed_minutes = 60
    settings["feed_refresh_minutes"] = max(
        MIN_FEED_REFRESH_MINUTES, min(MAX_FEED_REFRESH_MINUTES, feed_minutes)
    )
    if settings.get("proxy_mode") not in ALLOWED_PROXY_MODES:
        settings["proxy_mode"] = "auto"
    settings["proxy_url"] = str(settings.get("proxy_url") or "").strip()[:500]
    settings["app_wallpaper"] = str(settings.get("app_wallpaper") or "").strip()[:500]
    settings["sidebar_wallpaper"] = str(settings.get("sidebar_wallpaper") or "").strip()[:500]
    settings["auto_download_enabled"] = bool(settings.get("auto_download_enabled"))
    if settings.get("auto_download_scope") not in ("all", "selected"):
        settings["auto_download_scope"] = "all"
    settings["auto_download_authors"] = _normalize_author_ids(
        settings.get("auto_download_authors")
    )
    if settings.get("auto_download_r18") not in ("all", "r18", "safe"):
        settings["auto_download_r18"] = "all"
    settings["auto_download_skip_ai"] = bool(settings.get("auto_download_skip_ai"))
    settings["auto_download_include_ugoira"] = bool(
        settings.get("auto_download_include_ugoira")
    )
    settings["privacy_lock"] = bool(settings.get("privacy_lock"))
    settings["privacy_pin_hash"] = str(settings.get("privacy_pin_hash") or "").strip()
    settings["privacy_pin_salt"] = str(settings.get("privacy_pin_salt") or "").strip()
    settings["recent_authors"] = _normalize_recent_authors(settings.get("recent_authors"))
    last_author_id = settings.get("last_author_id")
    try:
        settings["last_author_id"] = int(last_author_id) if last_author_id is not None else None
    except (TypeError, ValueError):
        settings["last_author_id"] = None
    for key, value in raw.items():
        if key not in settings:
            settings[key] = value
    return settings


def load_settings() -> dict[str, Any]:
    if not SETTINGS_PATH.exists():
        return normalize_settings({})
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return normalize_settings({})
    return normalize_settings(raw)


def save_settings(settings: dict[str, Any]) -> dict[str, Any]:
    normalized = normalize_settings(settings)
    temp = SETTINGS_PATH.with_name(SETTINGS_PATH.name + ".tmp")
    temp.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temp, SETTINGS_PATH)
    return normalized

