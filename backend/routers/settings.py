from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body

from .. import gallery_sources
from ..config import (
    APP_VERSION,
    ALLOWED_FONT_SIZES,
    ALLOWED_CLOSE_BEHAVIORS,
    ALLOWED_PROXY_MODES,
    DATA_DIR,
    DEFAULT_SETTINGS,
    MAX_IMAGE_CONCURRENCY,
    MAX_PARALLEL_JOBS,
    MAX_FEED_REFRESH_MINUTES,
    MIN_FEED_REFRESH_MINUTES,
    PRIVATE_SETTING_KEYS,
    WORK_TEMPLATE_TOKENS,
    load_settings,
    normalize_settings,
    public_settings,
    save_settings,
    validate_template,
)
from ..errors import AppError
from ..network import manager as network_manager, normalize_proxy_url
from ..privacy import pin_is_set
from ..wallpaper_service import validate_wallpaper_path

router = APIRouter(prefix="/api/v1/settings", tags=["settings"])

_settings_lock = threading.RLock()


def _meta(settings: dict[str, Any]) -> dict[str, Any]:
    root = Path(str(settings.get("library_root") or ""))
    return {
        "defaults": public_settings(DEFAULT_SETTINGS),
        "tokens": list(WORK_TEMPLATE_TOKENS),
        "max_image_concurrency": MAX_IMAGE_CONCURRENCY,
        "max_parallel_jobs": MAX_PARALLEL_JOBS,
        "app_version": APP_VERSION,
        "data_dir": str(DATA_DIR),
        "library_root_exists": root.is_dir(),
    }


@router.get("")
@router.get("/")
def get_settings():
    with _settings_lock:
        settings = load_settings()
    return {"settings": public_settings(settings), "meta": _meta(settings)}


def _validate_library_root(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AppError("下载目录不能为空", code="invalid_library_root")
    root = Path(value.strip()).expanduser()
    if not os.path.isabs(str(root)):
        raise AppError("下载目录必须是完整路径，例如 G:\\P", code="invalid_library_root")
    try:
        gallery_sources.validate_download(root)
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            dir=str(root), prefix=".pixivstudio-write-", delete=True
        ) as check:
            check.write(b"ok")
            check.flush()
    except Exception as exc:  # noqa: BLE001
        raise AppError(
            f"无法使用这个下载目录：{exc}", code="invalid_library_root"
        ) from exc
    return str(root)


@router.put("")
@router.put("/")
def update_settings(payload: dict[str, Any] = Body(...)):
    allowed = set(DEFAULT_SETTINGS)
    unknown = sorted(key for key in payload if key not in allowed)
    private = sorted(key for key in payload if key in PRIVATE_SETTING_KEYS)
    if private:
        raise AppError(
            "隐私 PIN 只能通过隐私设置接口修改",
            code="invalid_privacy_pin",
        )
    if unknown:
        raise AppError(
            "未知设置项：" + "、".join(unknown), code="invalid_settings"
        )
    with _settings_lock:
        current = load_settings()
        updated = dict(current)
        if "library_root" in payload:
            updated["library_root"] = _validate_library_root(payload["library_root"])
        if "author_subfolder" in payload:
            if not isinstance(payload["author_subfolder"], bool):
                raise AppError("author_subfolder 必须是布尔值", code="invalid_settings")
            updated["author_subfolder"] = payload["author_subfolder"]
        if "work_folder_template" in payload:
            try:
                updated["work_folder_template"] = validate_template(
                    str(payload["work_folder_template"])
                )
            except ValueError as exc:
                raise AppError(str(exc), code="invalid_template") from exc
        if "image_concurrency" in payload:
            value = payload["image_concurrency"]
            if isinstance(value, bool) or not isinstance(value, int):
                raise AppError("下载并发必须是整数", code="invalid_settings")
            if not 1 <= value <= MAX_IMAGE_CONCURRENCY:
                raise AppError(
                    f"下载并发必须在 1 到 {MAX_IMAGE_CONCURRENCY} 之间",
                    code="invalid_settings",
                )
            updated["image_concurrency"] = value
        if "max_parallel_jobs" in payload:
            value = payload["max_parallel_jobs"]
            if isinstance(value, bool) or not isinstance(value, int):
                raise AppError("并行任务数必须是整数", code="invalid_settings")
            if not 1 <= value <= MAX_PARALLEL_JOBS:
                raise AppError(
                    f"并行任务数必须在 1 到 {MAX_PARALLEL_JOBS} 之间",
                    code="invalid_settings",
                )
            updated["max_parallel_jobs"] = value
        if "theme" in payload:
            if payload["theme"] not in ("light", "dark", "system"):
                raise AppError("主题只能是 light、dark 或 system", code="invalid_settings")
            updated["theme"] = payload["theme"]
        if "font_size" in payload:
            if payload["font_size"] not in ALLOWED_FONT_SIZES:
                raise AppError("字体大小只能是 small、standard 或 large", code="invalid_settings")
            updated["font_size"] = payload["font_size"]
        if "r18_blur" in payload:
            if not isinstance(payload["r18_blur"], bool):
                raise AppError("r18_blur 必须是布尔值", code="invalid_settings")
            updated["r18_blur"] = payload["r18_blur"]
        if "close_behavior" in payload:
            if payload["close_behavior"] not in ALLOWED_CLOSE_BEHAVIORS:
                raise AppError(
                    "close_behavior 只能是 ask、tray 或 exit",
                    code="invalid_settings",
                )
            updated["close_behavior"] = payload["close_behavior"]
        if "notifications_enabled" in payload:
            if not isinstance(payload["notifications_enabled"], bool):
                raise AppError(
                    "notifications_enabled 必须是布尔值", code="invalid_settings"
                )
            updated["notifications_enabled"] = payload["notifications_enabled"]
        if "auto_check_updates" in payload:
            if not isinstance(payload["auto_check_updates"], bool):
                raise AppError("auto_check_updates 必须是布尔值", code="invalid_settings")
            updated["auto_check_updates"] = payload["auto_check_updates"]
        if "auto_download_enabled" in payload:
            if not isinstance(payload["auto_download_enabled"], bool):
                raise AppError(
                    "auto_download_enabled 必须是布尔值",
                    code="invalid_settings",
                )
            updated["auto_download_enabled"] = payload["auto_download_enabled"]
        if "auto_download_scope" in payload:
            if payload["auto_download_scope"] not in ("all", "selected"):
                raise AppError(
                    "自动下载范围只能是 all 或 selected",
                    code="invalid_settings",
                )
            updated["auto_download_scope"] = payload["auto_download_scope"]
        if "auto_download_authors" in payload:
            value = payload["auto_download_authors"]
            if not isinstance(value, list):
                raise AppError(
                    "自动下载作者必须是作者 ID 数组",
                    code="invalid_settings",
                )
            try:
                updated["auto_download_authors"] = [
                    int(item) for item in value if int(item) > 0
                ]
            except (TypeError, ValueError) as exc:
                raise AppError(
                    "自动下载作者必须是作者 ID 数组",
                    code="invalid_settings",
                ) from exc
        if "auto_download_r18" in payload:
            if payload["auto_download_r18"] not in ("all", "r18", "safe"):
                raise AppError(
                    "自动下载 R-18 规则只能是 all、r18 或 safe",
                    code="invalid_settings",
                )
            updated["auto_download_r18"] = payload["auto_download_r18"]
        if "auto_download_skip_ai" in payload:
            if not isinstance(payload["auto_download_skip_ai"], bool):
                raise AppError(
                    "auto_download_skip_ai 必须是布尔值",
                    code="invalid_settings",
                )
            updated["auto_download_skip_ai"] = payload["auto_download_skip_ai"]
        if "auto_download_include_ugoira" in payload:
            if not isinstance(payload["auto_download_include_ugoira"], bool):
                raise AppError(
                    "auto_download_include_ugoira 必须是布尔值",
                    code="invalid_settings",
                )
            updated["auto_download_include_ugoira"] = payload[
                "auto_download_include_ugoira"
            ]
        if "privacy_lock" in payload:
            if not isinstance(payload["privacy_lock"], bool):
                raise AppError("privacy_lock 必须是布尔值", code="invalid_settings")
            updated["privacy_lock"] = payload["privacy_lock"]
            if payload["privacy_lock"] and not pin_is_set(updated):
                raise AppError(
                    "请先设置隐私 PIN，再开启启动时锁定",
                    code="privacy_pin_required",
                )
        if "feed_refresh_minutes" in payload:
            value = payload["feed_refresh_minutes"]
            if isinstance(value, bool) or not isinstance(value, int):
                raise AppError("feed_refresh_minutes 必须是整数", code="invalid_settings")
            if not MIN_FEED_REFRESH_MINUTES <= value <= MAX_FEED_REFRESH_MINUTES:
                raise AppError(
                    f"关注动态刷新间隔必须在 {MIN_FEED_REFRESH_MINUTES} 到 "
                    f"{MAX_FEED_REFRESH_MINUTES} 分钟之间",
                    code="invalid_settings",
                )
            updated["feed_refresh_minutes"] = value
        if "proxy_mode" in payload:
            if payload["proxy_mode"] not in ALLOWED_PROXY_MODES:
                raise AppError(
                    "proxy_mode 只能是 auto、direct 或 manual",
                    code="invalid_proxy_mode",
                )
            updated["proxy_mode"] = payload["proxy_mode"]
        if "proxy_url" in payload:
            value = payload["proxy_url"]
            if value is None:
                value = ""
            try:
                updated["proxy_url"] = normalize_proxy_url(value) or ""
            except ValueError as exc:
                raise AppError(str(exc), code="invalid_proxy_url") from exc
        if "app_wallpaper" in payload:
            updated["app_wallpaper"] = validate_wallpaper_path(
                payload["app_wallpaper"], Path(str(updated.get("library_root") or ""))
            )
        if "sidebar_wallpaper" in payload:
            updated["sidebar_wallpaper"] = validate_wallpaper_path(
                payload["sidebar_wallpaper"], Path(str(updated.get("library_root") or ""))
            )
        if "recent_authors" in payload:
            if not isinstance(payload["recent_authors"], list):
                raise AppError("recent_authors 必须是数组", code="invalid_settings")
            updated["recent_authors"] = payload["recent_authors"]
        if "last_author_id" in payload:
            value = payload["last_author_id"]
            if value is not None and (isinstance(value, bool) or not isinstance(value, int)):
                raise AppError("last_author_id 必须是整数或 null", code="invalid_settings")
            updated["last_author_id"] = value
        normalized = save_settings(updated)
        if "proxy_mode" in payload or "proxy_url" in payload:
            network_manager.invalidate()
    return {"settings": public_settings(normalized), "meta": _meta(normalized)}

