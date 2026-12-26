from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from . import runtime
from .config import APP_VERSION, DATA_DIR, load_settings
from .errors import AppError
from .network import UA, ProxyAwareSession
from .timeutil import now_iso

logger = logging.getLogger(__name__)

UPDATE_STATE_PATH = DATA_DIR / "update_state.json"
UPDATE_DIR = DATA_DIR / "updates"

UPDATE_GITHUB_RELEASES_URL = "https://github.com/24357/PixivStudio/releases"
UPDATE_QUARK_URL = "https://pan.quark.cn/s/d3eca3ef9b5f"
UPDATE_MANIFEST_URLS = (
    "https://github.com/24357/PixivStudio/releases/latest/download/latest.json",
    "https://raw.githubusercontent.com/24357/PixivStudio/main/updates/latest.json",
)

CACHE_TTL_SECONDS = 21600
CONNECT_TIMEOUT = 6.0
READ_TIMEOUT = 20.0
MAX_MANIFEST_BYTES = 2097152
MAX_INSTALLER_BYTES = 536870912
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VERSION_RE = re.compile(r"^[0-9]+(?:\.[0-9]+){0,3}$")
ALLOWED_DOWNLOAD_HOSTS = {
    "github.com",
    "raw.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
}


def parse_version(value: Any) -> tuple[int, ...]:
    text = str(value or "").strip().lstrip("vV")
    if not VERSION_RE.match(text):
        return ()
    return tuple(int(part) for part in text.split("."))


def is_newer_version(latest: Any, current: Any) -> bool:
    left = parse_version(latest)
    right = parse_version(current)
    if not left or not right:
        return False
    width = max(len(left), len(right))
    return left + (0,) * (width - len(left)) > right + (0,) * (width - len(right))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _manifest_urls() -> tuple[str, ...]:
    override = os.environ.get("PIXIVSTUDIO_UPDATE_MANIFEST_URL", "").strip()
    if override:
        return (override,) + UPDATE_MANIFEST_URLS
    return UPDATE_MANIFEST_URLS


def _manifest_host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _allowed_download_hosts(manifest_url: str) -> set[str]:
    hosts = set(ALLOWED_DOWNLOAD_HOSTS)
    manifest_host = _manifest_host(manifest_url)
    if manifest_host:
        hosts.add(manifest_host)
    return hosts


def _validate_download_url(url: Any) -> str:
    text = str(url or "").strip()
    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    loopback = host in {"localhost", "127.0.0.1", "::1"}
    if not parsed.hostname or (
        parsed.scheme != "https" and not (parsed.scheme == "http" and loopback)
    ):
        raise AppError("更新清单中的下载地址不安全", code="invalid_update_manifest")
    return text


def validate_manifest(raw: Any, source_url: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise AppError("更新清单格式不正确", code="invalid_update_manifest")
    version = str(raw.get("version") or "").strip().lstrip("vV")
    if not VERSION_RE.match(version):
        raise AppError("更新清单缺少有效的版本号", code="invalid_update_manifest")
    installer = raw.get("installer")
    if not isinstance(installer, dict):
        raise AppError("更新清单缺少安装包信息", code="invalid_update_manifest")
    url = _validate_download_url(installer.get("url"))
    host = _manifest_host(url)
    if host not in _allowed_download_hosts(source_url):
        raise AppError("更新安装包来自未知站点", code="invalid_update_manifest")
    sha256 = str(installer.get("sha256") or "").strip().lower()
    if not SHA256_RE.match(sha256):
        raise AppError("更新清单缺少有效的 SHA-256", code="invalid_update_manifest")
    try:
        size = int(installer.get("size") or 0)
    except (TypeError, ValueError) as exc:
        raise AppError("更新清单中的安装包大小无效", code="invalid_update_manifest") from exc
    if size <= 0 or size > MAX_INSTALLER_BYTES:
        raise AppError("更新清单中的安装包大小无效", code="invalid_update_manifest")
    notes = str(raw.get("notes") or "").strip()
    if len(notes) > 12000:
        notes = notes[:12000].rstrip() + "…"
    minimum_version = str(raw.get("minimum_version") or "").strip().lstrip("vV")
    if minimum_version and not VERSION_RE.match(minimum_version):
        minimum_version = ""
    channels = raw.get("channels") if isinstance(raw.get("channels"), dict) else {}
    return {
        "version": version,
        "published_at": str(raw.get("published_at") or ""),
        "notes": notes,
        "installer": {
            "url": url,
            "size": size,
            "sha256": sha256,
            "filename": str(
                installer.get("filename")
                or f"PixivStudio-Setup-{version}.exe"
            ),
        },
        "channels": {
            "github": str(channels.get("github") or UPDATE_GITHUB_RELEASES_URL),
            "quark": str(channels.get("quark") or UPDATE_QUARK_URL),
        },
        "minimum_version": minimum_version,
        "source_url": source_url,
    }


class UpdateManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state = self._load_state()
        self._download = {
            "state": "idle",
            "version": None,
            "percent": 0.0,
            "downloaded": 0,
            "total": 0,
            "path": None,
            "message": "",
            "started_at": None,
            "finished_at": None,
        }
        self._download_lock = threading.Lock()
        self._refresh_ready_download()

    def _load_state(self) -> dict[str, Any]:
        try:
            raw = json.loads(UPDATE_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return raw
        except FileNotFoundError:
            pass
        except Exception:
            logger.warning("Unable to read update state", exc_info=True)
        return {}

    def _save_state(self) -> None:
        try:
            _write_json(UPDATE_STATE_PATH, self._state)
        except Exception:
            logger.warning("Unable to save update state", exc_info=True)

    def _refresh_ready_download(self) -> None:
        cached = self._state.get("download")
        if not isinstance(cached, dict):
            return
        if cached.get("state") != "ready":
            return
        path_value = str(cached.get("path") or "")
        manifest = self._state.get("manifest")
        if not path_value or not isinstance(manifest, dict):
            return
        path = Path(path_value)
        if not path.is_file():
            return
        try:
            if str(cached.get("version")) != str(manifest.get("version")):
                return
            if _sha256(path) != str(manifest.get("installer", {}).get("sha256") or ""):
                return
        except OSError:
            return
        self._download = dict(cached)

    def _fetch_manifest(self) -> tuple[dict[str, Any], str]:
        timeout = (CONNECT_TIMEOUT, READ_TIMEOUT)
        headers = {"User-Agent": UA, "Accept": "application/json"}
        errors = []
        session = ProxyAwareSession()
        try:
            for url in _manifest_urls():
                try:
                    response = session.get(
                        url,
                        headers=headers,
                        timeout=timeout,
                        allow_redirects=True,
                    )
                    if response.status_code != 200:
                        errors.append(f"{url} -> HTTP {response.status_code}")
                        continue
                    if len(response.content) > MAX_MANIFEST_BYTES:
                        errors.append(f"{url} -> 清单过大")
                        continue
                    payload = response.json()
                    manifest = validate_manifest(payload, url)
                    return manifest, url
                except (requests.RequestException, ValueError, AppError) as exc:
                    logger.warning("Update manifest source failed: %s -> %s", url, exc)
                    errors.append(f"{url} -> {exc}")
                    continue
        finally:
            session.close()
        raise AppError(
            "暂时无法连接更新服务" + (f"：{errors[-1]}" if errors else ""),
            code="update_check_failed",
        )

    def check(self, force: bool = False) -> dict[str, Any]:
        with self._lock:
            checked_at = self._state.get("checked_at")
            fresh = False
            if checked_at:
                try:
                    fresh = time.time() - float(checked_at) <= CACHE_TTL_SECONDS
                except (TypeError, ValueError):
                    fresh = False
            if force or not fresh or not isinstance(self._state.get("manifest"), dict):
                try:
                    manifest, _ = self._fetch_manifest()
                    self._state["manifest"] = manifest
                    self._state["checked_at"] = time.time()
                    self._state["last_error"] = None
                    self._save_state()
                except AppError as exc:
                    self._state["last_error"] = exc.message
                    self._save_state()
            return self._payload()

    def state(self) -> dict[str, Any]:
        with self._lock:
            return self._payload()

    def _payload(self) -> dict[str, Any]:
        manifest = self._state.get("manifest")
        checked_ts = self._state.get("checked_at")
        auto_check = bool(load_settings().get("auto_check_updates", True))
        skipped_version = str(self._state.get("skipped_version") or "")
        error = str(self._state.get("last_error") or "") or None
        if not isinstance(manifest, dict):
            return {
                "current_version": APP_VERSION,
                "latest_version": None,
                "available": False,
                "skipped": False,
                "notes": "",
                "published_at": "",
                "size": 0,
                "sha256": "",
                "installer_url": "",
                "channels": {
                    "github": UPDATE_GITHUB_RELEASES_URL,
                    "quark": UPDATE_QUARK_URL,
                },
                "minimum_version": None,
                "checked_at": None,
                "checked_at_iso": "",
                "cached": False,
                "error": error,
                "auto_check": auto_check,
                "download": self._download_snapshot(),
                "install_supported": True,
            }
        installer = manifest.get("installer") or {}
        latest = str(manifest.get("version") or "")
        available = is_newer_version(latest, APP_VERSION)
        minimum = str(manifest.get("minimum_version") or "")
        compatible = True
        if minimum and parse_version(APP_VERSION) and parse_version(minimum):
            compatible = parse_version(APP_VERSION) >= parse_version(minimum)
        cached = False
        if checked_ts:
            try:
                cached = time.time() - float(checked_ts) > CACHE_TTL_SECONDS
            except (TypeError, ValueError):
                cached = False
        return {
            "current_version": APP_VERSION,
            "latest_version": latest,
            "available": available,
            "skipped": bool(available and skipped_version == latest),
            "notes": str(manifest.get("notes") or ""),
            "published_at": str(manifest.get("published_at") or ""),
            "size": int(installer.get("size") or 0),
            "sha256": str(installer.get("sha256") or ""),
            "installer_url": str(installer.get("url") or ""),
            "channels": manifest.get("channels")
            or {
                "github": UPDATE_GITHUB_RELEASES_URL,
                "quark": UPDATE_QUARK_URL,
            },
            "minimum_version": minimum or None,
            "compatible": compatible,
            "checked_at": checked_ts,
            "checked_at_iso": (
                time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(float(checked_ts)))
                if checked_ts
                else ""
            ),
            "cached": cached,
            "error": error,
            "auto_check": auto_check,
            "download": self._download_snapshot(),
            "install_supported": os.name == "nt",
        }

    def skip(self, version: str) -> dict[str, Any]:
        value = str(version or "").strip().lstrip("vV")
        if not VERSION_RE.match(value):
            raise AppError("版本号无效", code="invalid_version")
        with self._lock:
            self._state["skipped_version"] = value
            self._save_state()
            return self._payload()

    def clear_skip(self) -> dict[str, Any]:
        with self._lock:
            self._state.pop("skipped_version", None)
            self._save_state()
            return self._payload()

    def _download_snapshot(self) -> dict[str, Any]:
        with self._download_lock:
            return dict(self._download)

    def start_download(self) -> dict[str, Any]:
        payload = self.check(force=False)
        if not payload.get("available"):
            raise AppError("当前没有可用的新版本", code="no_update")
        if not payload.get("compatible"):
            raise AppError(
                "当前版本过旧，请先从更新页面手动下载安装最新版",
                code="update_requires_manual_install",
            )
        manifest = self._state.get("manifest") or {}
        version = str(manifest.get("version") or "")
        with self._download_lock:
            current = dict(self._download)
            if (
                current.get("state") == "ready"
                and str(current.get("version")) == version
                and current.get("path")
                and Path(str(current["path"])).is_file()
            ):
                return self._payload()
            if current.get("state") == "downloading":
                return self._payload()
            self._download = {
                "state": "downloading",
                "version": version,
                "percent": 0.0,
                "downloaded": 0,
                "total": int((manifest.get("installer") or {}).get("size") or 0),
                "path": None,
                "message": "正在准备下载…",
                "started_at": now_iso(),
                "finished_at": None,
            }
        thread = threading.Thread(
            target=self._download_worker,
            name="pixivstudio-update-download",
            daemon=True,
        )
        thread.start()
        return self._payload()

    def _set_download(self, **fields: Any) -> None:
        with self._download_lock:
            self._download.update(fields)
            snapshot = dict(self._download)
        self._state["download"] = snapshot
        self._save_state()

    def _download_worker(self) -> None:
        manifest = self._state.get("manifest") or {}
        installer = manifest.get("installer") or {}
        version = str(manifest.get("version") or "")
        url = str(installer.get("url") or "")
        expected_size = int(installer.get("size") or 0)
        expected_hash = str(installer.get("sha256") or "").lower()
        filename = str(installer.get("filename") or f"PixivStudio-Setup-{version}.exe")
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(filename).name)
        if filename in {"", ".", ".."}:
            filename = f"PixivStudio-Setup-{version}.exe"
        UPDATE_DIR.mkdir(parents=True, exist_ok=True)
        target = UPDATE_DIR / filename
        part = target.with_name(target.name + ".part")
        session = ProxyAwareSession()
        try:
            with session.get(
                url,
                headers={"User-Agent": UA, "Accept": "application/octet-stream"},
                stream=True,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
                allow_redirects=True,
            ) as response:
                if response.status_code != 200:
                    raise RuntimeError(f"下载失败（HTTP {response.status_code}）")
                content_length = int(response.headers.get("Content-Length") or 0)
                total = content_length or expected_size
                downloaded = 0
                last_report = 0.0
                with part.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=262144):
                        if not chunk:
                            continue
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if downloaded > MAX_INSTALLER_BYTES:
                            raise RuntimeError("安装包大小超过允许范围")
                        now = time.monotonic()
                        if now - last_report >= 0.25:
                            last_report = now
                            self._set_download(
                                downloaded=downloaded,
                                total=total,
                                percent=downloaded / total * 100.0 if total else 0.0,
                                message="正在下载安装包…",
                            )
                self._set_download(
                    downloaded=downloaded,
                    total=total,
                    percent=100.0 if total else 0.0,
                    message="正在校验安装包…",
                )
            if expected_size and part.stat().st_size != expected_size:
                raise RuntimeError(
                    f"安装包大小不正确（应为 {expected_size}，实际 {part.stat().st_size}）"
                )
            actual_hash = _sha256(part)
            if actual_hash != expected_hash:
                raise RuntimeError("SHA-256 校验失败，安装包可能损坏")
            os.replace(part, target)
            self._set_download(
                state="ready",
                version=version,
                percent=100.0,
                downloaded=part.stat().st_size if part.exists() else target.stat().st_size,
                total=expected_size,
                path=str(target),
                message="下载完成，已通过校验",
                finished_at=now_iso(),
            )
            logger.info("Update %s downloaded to %s", version, target)
        except Exception as exc:
            logger.warning("Update download failed: %s", exc)
            try:
                part.unlink(missing_ok=True)
            except OSError:
                pass
            self._set_download(
                state="error",
                message=str(exc) or "下载失败",
                finished_at=now_iso(),
            )
        finally:
            session.close()

    def install(self) -> dict[str, Any]:
        if os.name != "nt":
            raise AppError("自动安装当前只支持 Windows", code="update_install_unsupported")
        payload = self.check(force=False)
        if not payload.get("available"):
            raise AppError("当前没有可用的新版本", code="no_update")
        if not payload.get("compatible"):
            raise AppError(
                "当前版本过旧，请先手动下载安装最新版",
                code="update_requires_manual_install",
            )
        download = payload.get("download") or {}
        if download.get("state") != "ready":
            raise AppError("更新包还没有下载完成", code="update_not_ready")
        manifest = self._state.get("manifest") or {}
        installer = manifest.get("installer") or {}
        path = Path(str(download.get("path") or ""))
        if not path.is_file():
            raise AppError("更新文件已丢失，请重新下载", code="update_file_missing")
        if _sha256(path) != str(installer.get("sha256") or "").lower():
            raise AppError("更新文件校验失败，请重新下载", code="update_hash_mismatch")
        current_exe = Path(sys_executable()).resolve()
        if current_exe.name.lower() != "pixivstudio.exe":
            logger.warning("Updating from unexpected executable: %s", current_exe)
        install_dir = current_exe.parent
        log_path = UPDATE_DIR / "install.log"
        script_path = UPDATE_DIR / "apply-update.ps1"
        script = self._build_install_script(
            installer=path,
            target_dir=install_dir,
            target_exe=current_exe,
            log_path=log_path,
            version=str(manifest.get("version") or ""),
        )
        try:
            UPDATE_DIR.mkdir(parents=True, exist_ok=True)
            script_path.write_text(script, encoding="utf-8")
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            helper_env = os.environ.copy()
            for key in list(helper_env):
                upper = key.upper()
                if (
                    upper.startswith("_PYI_")
                    or upper.startswith("_MEIPASS")
                    or upper.startswith("PYINSTALLER_")
                ):
                    helper_env.pop(key, None)
            subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-WindowStyle",
                    "Hidden",
                    "-File",
                    str(script_path),
                ],
                creationflags=flags,
                close_fds=True,
                env=helper_env,
            )
        except Exception as exc:
            logger.exception("Unable to start update installer")
            raise AppError(f"无法启动更新程序：{exc}", code="update_install_failed") from exc
        self._set_download(message="正在关闭应用并安装新版本…")
        self._schedule_exit()
        return {
            "started": True,
            "version": str(manifest.get("version") or ""),
            "message": "应用即将关闭并安装新版本",
        }

    @staticmethod
    def _ps_quote(value: str) -> str:
        return "'" + str(value).replace("'", "''") + "'"

    def _build_install_script(
        self,
        *,
        installer: Path,
        target_dir: Path,
        target_exe: Path,
        log_path: Path,
        version: str,
    ) -> str:
        installer_q = self._ps_quote(str(installer))
        target_dir_q = self._ps_quote(str(target_dir))
        target_exe_q = self._ps_quote(str(target_exe))
        log_q = self._ps_quote(str(log_path))
        version_q = self._ps_quote(version)
        return f"""$ErrorActionPreference = 'Stop'
$log = {log_q}
$version = {version_q}
function Write-Log([string]$message) {{
    try {{
        Add-Content -LiteralPath $log -Value ("[{{0}}] {{1}}" -f (Get-Date).ToString('s'), $message) -Encoding UTF8
    }} catch {{ }}
}}
Start-Sleep -Milliseconds 2200
try {{
    Write-Log "starting installer for v$version"
    $installer = {installer_q}
    $targetDir = {target_dir_q}
    $targetExe = {target_exe_q}
    $arguments = @(
        '/SILENT',
        '/SUPPRESSMSGBOXES',
        '/NORESTART',
        '/CLOSEAPPLICATIONS',
        ('/DIR="' + $targetDir + '"')
    )
    $process = Start-Process -FilePath $installer -ArgumentList $arguments -PassThru -Wait
    Write-Log ("installer exited with code " + $process.ExitCode)
    if ($process.ExitCode -ne 0) {{
        Write-Log "installation failed; leaving the current version untouched"
        exit $process.ExitCode
    }}
    # Give Windows / the security scanner a moment to finish touching the
    # freshly replaced one-file executable before starting it again.
    Start-Sleep -Milliseconds 5000
    if (Test-Path -LiteralPath $targetExe) {{
        Start-Process -FilePath $targetExe
        Write-Log "started updated application"
    }} else {{
        Write-Log "updated executable was not found: $targetExe"
    }}
}} catch {{
    Write-Log ($_.Exception.ToString())
    exit 1
}}
"""

    def _schedule_exit(self) -> None:
        def _exit() -> None:
            desktop = getattr(runtime, "desktop", None)
            try:
                if desktop is not None and hasattr(desktop, "exit_app"):
                    desktop.exit_app()
                    return
            except Exception:
                logger.exception("Unable to close the desktop window")
            os._exit(0)

        timer = threading.Timer(0.55, _exit)
        timer.daemon = True
        timer.start()


def sys_executable() -> str:
    import sys

    return sys.executable


manager = UpdateManager()
