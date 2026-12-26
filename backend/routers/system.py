from __future__ import annotations

import logging
import os
import subprocess
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Body

from .. import gallery_sources
from ..config import APP_VERSION, load_settings
from ..errors import AppError
from ..runtime import db, images

router = APIRouter(prefix="/api/v1/system", tags=["system"])
logger = logging.getLogger(__name__)

UPDATE_GITHUB_REPO_PATH = "/24357/PixivStudio"
UPDATE_QUARK_PATH = "/s/d3eca3ef9b5f"


def is_allowed_open_url(url: str) -> bool:
    """Allow only documentation links and the official update channels."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    if host == "pixiv.net" or host.endswith(".pixiv.net"):
        return True
    path = parsed.path.rstrip("/") or "/"
    if host == "github.com":
        return path == UPDATE_GITHUB_REPO_PATH or path.startswith(
            UPDATE_GITHUB_REPO_PATH + "/"
        )
    if host == "pan.quark.cn":
        return path == UPDATE_QUARK_PATH
    return False


@router.get("/health")
def health():
    return {"status": "ok", "version": APP_VERSION}


@router.post("/select-folder")
def select_folder(payload: dict[str, Any] = Body(default={})):
    if os.name != "nt":
        raise AppError("文件夹选择器当前只支持 Windows", code="unsupported")
    initial = str(payload.get("initial") or "")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms\n"
        "Add-Type -AssemblyName System.Drawing\n"
        "$dialog = New-Object System.Windows.Forms.FolderBrowserDialog\n"
        "$dialog.Description = '选择 Pixiv Studio 下载保存目录'\n"
        "$dialog.ShowNewFolderButton = $true\n"
        "if ($env:PIXIVSTUDIO_INITIAL_FOLDER -and (Test-Path -LiteralPath $env:PIXIVSTUDIO_INITIAL_FOLDER)) "
        "{ $dialog.SelectedPath = $env:PIXIVSTUDIO_INITIAL_FOLDER }\n"
        "$result = $dialog.ShowDialog()\n"
        "if ($result -eq [System.Windows.Forms.DialogResult]::OK) "
        "{ [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
        "[Console]::Out.Write($dialog.SelectedPath) }\n"
    )
    if payload.get("backup"):
        script = script.replace("选择 Pixiv Studio 下载保存目录","选择备份保存目录")
    if payload.get("gallery"):
        script = script.replace("选择 Pixiv Studio 下载保存目录","添加只读图片来源，原文件不会移动").replace("ShowNewFolderButton = $true","ShowNewFolderButton = $false")
    env = os.environ.copy()
    env["PIXIVSTUDIO_INITIAL_FOLDER"] = initial
    try:
        result = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-STA",
                "-WindowStyle",
                "Hidden",
                "-Command",
                script,
            ],
            capture_output=True,
            timeout=300,
            env=env,
        )
    except Exception as exc:  # noqa: BLE001
        raise AppError(f"无法打开文件夹选择器：{exc}", code="folder_picker_failed") from exc
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise AppError(
            "文件夹选择器执行失败" + (f"：{detail}" if detail else ""),
            code="folder_picker_failed",
        )
    selected = result.stdout.decode("utf-8", "replace").strip()
    return {"path": selected or None}


def _allowed_folders() -> list[Path]:
    settings = load_settings()
    allowed: list[Path] = []
    root_value = str(settings.get("library_root") or "")
    if root_value:
        allowed.append(Path(root_value))
    allowed.extend(Path(r["path"]) for r in gallery_sources.rows() if not r["paused"])
    for item in db.list_library():
        if item.get("folder"):
            allowed.append(Path(str(item["folder"])))
    for job in db.list_jobs(1000):
        if job.get("folder"):
            allowed.append(Path(str(job["folder"])))
    return [path.resolve() for path in allowed if str(path)]


@router.post("/open-folder")
def open_folder(payload: dict[str, Any] = Body(...)):
    raw = str(payload.get("path") or "").strip()
    if not raw:
        raise AppError("没有可打开的目录", code="invalid_path")
    target = Path(raw)
    if not target.is_dir():
        raise AppError("目录不存在或已经被移动", code="not_found", status_code=404)
    resolved = target.resolve()
    allowed = _allowed_folders()
    okay = any(resolved == base or base in resolved.parents for base in allowed)
    if not okay:
        raise AppError("不允许打开下载库之外的目录", code="forbidden", status_code=403)
    try:
        if os.name == "nt":
            os.startfile(str(resolved))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(resolved)])
    except Exception as exc:  # noqa: BLE001
        raise AppError(f"无法打开目录：{exc}", code="open_failed") from exc
    return {"opened": True}


@router.post("/open-url")
def open_url(payload: dict[str, Any] = Body(...)):
    url = str(payload.get("url") or "").strip()
    if not is_allowed_open_url(url):
        raise AppError(
            "只允许打开 Pixiv 官方页面、GitHub 发布页和夸克网盘分享页",
            code="invalid_url",
        )
    webbrowser.open(url, new=2)
    return {"opened": True}


@router.get("/cache")
def cache_info():
    info = images.info()
    return {
        "files": info["files"],
        "bytes": info["bytes"],
    }


@router.post("/cache/clear")
def clear_cache():
    return images.clear()
