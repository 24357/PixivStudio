from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import requests
import websocket

from .config import COOKIE_STORE_PATH, EDGE_PROFILE_ROOT
from .cookie_store import (
    CookieStore,
    cookie_to_requests,
    has_phpsessid,
    normalize_cookies,
)
from .errors import AppError
from .network import manager as network
from .pixiv_client import PixivClient

logger = logging.getLogger(__name__)


def _find_edge() -> Path | None:
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    found = shutil.which("msedge")
    if found:
        return Path(found)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidate = Path(local) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if candidate.is_file():
            return candidate
    return None


def _public_user(user_data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not user_data:
        return None
    return {
        "id": str(user_data.get("id") or ""),
        "pixiv_id": str(user_data.get("pixivId") or ""),
        "name": str(user_data.get("name") or ""),
        "profile_img": str(user_data.get("profileImg") or ""),
        "profile_img_big": str(user_data.get("profileImgBig") or ""),
        "premium": bool(user_data.get("premium")),
        "x_restrict": int(user_data.get("xRestrict") or 0),
        "hide_ai_works": bool(user_data.get("hideAiWorks")),
        "is_sensitive_viewable": bool(user_data.get("isSensitiveViewable")),
    }


def _cdp_call(ws: websocket.WebSocket, message_id: int, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    ws.send(json.dumps({"id": message_id, "method": method, "params": params or {}}))
    deadline = time.time() + 8
    while time.time() < deadline:
        remaining = max(0.5, deadline - time.time())
        ws.settimeout(remaining)
        message = json.loads(ws.recv())
        if message.get("id") == message_id:
            return message
    raise TimeoutError(f"CDP command timed out: {method}")


class AuthService:
    def __init__(self) -> None:
        self.store = CookieStore(COOKIE_STORE_PATH)
        self._cookie_lock = threading.RLock()
        self._status_lock = threading.RLock()
        self._last_status: dict[str, Any] | None = None
        self._last_status_time = 0.0
        self._status_warning: str | None = None
        self._login_lock = threading.RLock()
        self._login_thread: threading.Thread | None = None
        self._login_process: subprocess.Popen[Any] | None = None
        self._login_stop: threading.Event | None = None
        self._login_state: dict[str, Any] = self._empty_login_state()

    @staticmethod
    def _empty_login_state() -> dict[str, Any]:
        return {
            "state": "idle",
            "error": None,
            "message": None,
            "started_at": None,
            "finished_at": None,
        }

    def _set_login_state(self, state: str, *, error: str | None = None, message: str | None = None) -> None:
        with self._login_lock:
            self._login_state = {
                "state": state,
                "error": error,
                "message": message,
                "started_at": self._login_state.get("started_at") if state == "waiting" else self._login_state.get("started_at"),
                "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z") if state != "waiting" else None,
            }
            if state == "waiting":
                self._login_state["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")

    def login_state(self) -> dict[str, Any]:
        with self._login_lock:
            return dict(self._login_state)

    def _invalidate_status(self) -> None:
        with self._status_lock:
            self._last_status_time = 0.0
            self._status_warning = None

    def get_cookies(self) -> list[dict[str, Any]]:
        return self.store.load()

    def _validate_cookies(self, cookies: list[dict[str, Any]]) -> dict[str, Any] | None:
        client = PixivClient(cookies)
        try:
            return client.self_info()
        finally:
            client.close()

    def _cache_user(self, user_data: dict[str, Any] | None) -> dict[str, Any]:
        payload = {
            "logged_in": bool(user_data),
            "user": _public_user(user_data),
            "warning": None,
        }
        with self._status_lock:
            self._last_status = payload
            self._last_status_time = time.monotonic()
            self._status_warning = None
        return payload

    def status(self, force: bool = False) -> dict[str, Any]:
        cookies = self.get_cookies()
        login = self.login_state()
        now = time.monotonic()
        with self._status_lock:
            if (
                not force
                and self._last_status is not None
                and now - self._last_status_time < 20
            ):
                result = dict(self._last_status)
                result["login"] = login
                return result
        if not cookies:
            with self._status_lock:
                self._last_status = {"logged_in": False, "user": None, "warning": None}
                self._last_status_time = time.monotonic()
            return {
                "logged_in": False,
                "user": None,
                "warning": None,
                "login": login,
            }
        try:
            user_data = self._validate_cookies(cookies)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Auth validation failed: %s", exc)
            with self._status_lock:
                cached = dict(self._last_status) if self._last_status else None
            if cached is None:
                cached = {
                    "logged_in": has_phpsessid(cookies),
                    "user": None,
                    "warning": "暂时无法验证登录状态，请检查网络",
                }
            cached["warning"] = "暂时无法验证登录状态，请检查网络"
            cached["login"] = login
            return cached
        if user_data is None:
            with self._cookie_lock:
                self.store.clear()
            self._invalidate_status()
            with self._status_lock:
                self._last_status = {"logged_in": False, "user": None, "warning": None}
                self._last_status_time = time.monotonic()
            return {
                "logged_in": False,
                "user": None,
                "warning": None,
                "login": login,
            }
        payload = self._cache_user(user_data)
        payload["login"] = login
        return payload

    def is_logged_in(self) -> bool:
        return bool(self.status().get("logged_in"))

    def client(self) -> PixivClient:
        return PixivClient(self.get_cookies())

    def logout(self) -> dict[str, Any]:
        self.cancel_edge_login()
        with self._cookie_lock:
            self.store.clear()
        self._invalidate_status()
        return self.status(force=True)

    def start_edge_login(self) -> dict[str, Any]:
        edge = _find_edge()
        if edge is None:
            raise AppError(
                "没有找到 Microsoft Edge，请先安装 Edge 浏览器",
                code="edge_not_found",
            )
        with self._login_lock:
            if self._login_state.get("state") == "waiting":
                raise AppError(
                    "登录窗口已经打开，请先在 Edge 中完成登录",
                    code="login_in_progress",
                    status_code=409,
                )
            self._login_state = self._empty_login_state()
            self._login_state["state"] = "waiting"
            self._login_state["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            self._login_state["message"] = "请在弹出的 Edge 窗口中完成 Pixiv 登录"
            stop_event = threading.Event()
            self._login_stop = stop_event
            profile_dir = Path(
                tempfile.mkdtemp(prefix="login-", dir=str(EDGE_PROFILE_ROOT))
            )
            thread = threading.Thread(
                target=self._edge_login_worker,
                args=(edge, profile_dir, stop_event),
                name="edge-login",
                daemon=True,
            )
            self._login_thread = thread
            thread.start()
        return self.login_state()

    def cancel_edge_login(self) -> dict[str, Any]:
        with self._login_lock:
            if self._login_stop is not None:
                self._login_stop.set()
            process = self._login_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except Exception:  # noqa: BLE001
                pass
        return self.login_state()

    def _wait_for_port(self, profile_dir: Path, process: subprocess.Popen[Any], stop_event: threading.Event, timeout: float = 30.0) -> int | None:
        deadline = time.time() + timeout
        port_file = profile_dir / "DevToolsActivePort"
        while time.time() < deadline:
            if stop_event.is_set() or process.poll() is not None:
                return None
            if port_file.exists():
                try:
                    lines = port_file.read_text(encoding="utf-8").splitlines()
                    if lines and lines[0].strip().isdigit():
                        return int(lines[0].strip())
                except OSError:
                    pass
            time.sleep(0.4)
        return None

    def _page_target(self, port: int, process: subprocess.Popen[Any], stop_event: threading.Event, timeout: float = 30.0) -> dict[str, Any] | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if stop_event.is_set() or process.poll() is not None:
                return None
            try:
                direct = requests.Session()
                direct.trust_env = False
                try:
                    targets = direct.get(
                        f"http://127.0.0.1:{port}/json/list", timeout=2
                    ).json()
                finally:
                    direct.close()
            except Exception:  # noqa: BLE001
                targets = []
            if isinstance(targets, list):
                pages = [item for item in targets if item.get("type") == "page"]
                pixiv_pages = [item for item in pages if "pixiv.net" in str(item.get("url") or "")]
                if pixiv_pages:
                    return pixiv_pages[0]
                if pages:
                    return pages[0]
            time.sleep(0.5)
        return None

    def _edge_login_worker(
        self,
        edge: Path,
        profile_dir: Path,
        stop_event: threading.Event,
    ) -> None:
        process: subprocess.Popen[Any] | None = None
        ws: websocket.WebSocket | None = None
        success = False
        error: str | None = None
        try:
            args = [
                str(edge),
                f"--user-data-dir={profile_dir}",
                "--remote-debugging-port=0",
                "--remote-allow-origins=*",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-background-mode",
                "--disable-features=msEdgeFirstRunExperience,msEdgeSidebarV2",
            ]
            proxy = network.active_proxy()
            if proxy:
                args.append(f"--proxy-server={proxy}")
            args += [
                "--new-window",
                "https://www.pixiv.net/login.php?return_to=%2F",
            ]
            logger.info("Launching Edge login window")
            process = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            with self._login_lock:
                self._login_process = process
            port = self._wait_for_port(profile_dir, process, stop_event)
            if port is None:
                if stop_event.is_set():
                    error = "已取消登录"
                elif process.poll() is not None:
                    error = "Edge 登录窗口已关闭"
                else:
                    error = "Edge 启动失败或响应超时"
                return
            target = self._page_target(port, process, stop_event)
            if target is None:
                error = "没有找到 Pixiv 登录页面"
                return
            ws_url = target.get("webSocketDebuggerUrl")
            if not ws_url:
                error = "无法连接到登录页面"
                return
            ws = websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
            message_id = 1
            _cdp_call(ws, message_id, "Network.enable")
            message_id += 1
            deadline = time.time() + 600
            last_check = 0.0
            while time.time() < deadline:
                if stop_event.is_set():
                    error = "已取消登录"
                    return
                if process.poll() is not None:
                    error = "Edge 登录窗口已关闭"
                    return
                now = time.monotonic()
                if now - last_check < 1.5:
                    time.sleep(0.25)
                    continue
                last_check = now
                try:
                    response = _cdp_call(
                        ws, message_id, "Network.getAllCookies"
                    )
                    message_id += 1
                except Exception as exc:  # noqa: BLE001
                    error = "登录窗口连接已断开"
                    logger.info("CDP connection ended: %s", exc)
                    return
                cookies = response.get("result", {}).get("cookies", [])
                pixiv_cookies = normalize_cookies(
                    [cookie for cookie in cookies if "pixiv" in str(cookie.get("domain") or "")]
                )
                if not has_phpsessid(pixiv_cookies):
                    continue
                try:
                    user_data = self._validate_cookies(pixiv_cookies)
                except Exception as exc:  # noqa: BLE001
                    logger.info("Login session not ready yet: %s", exc)
                    continue
                if user_data is None:
                    continue
                with self._cookie_lock:
                    self.store.save(pixiv_cookies)
                self._invalidate_status()
                self._cache_user(user_data)
                with self._login_lock:
                    self._login_state["state"] = "success"
                    self._login_state["error"] = None
                    self._login_state["message"] = "登录成功"
                    self._login_state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
                success = True
                return
            error = "登录等待超时，请重试"
        except Exception as exc:  # noqa: BLE001
            logger.exception("Edge login failed")
            error = f"登录失败：{exc}"
        finally:
            if ws is not None:
                try:
                    ws.close()
                except Exception:  # noqa: BLE001
                    pass
            if process is not None:
                try:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=4)
                except Exception:  # noqa: BLE001
                    try:
                        process.kill()
                    except Exception:
                        pass
            try:
                shutil.rmtree(profile_dir, ignore_errors=True)
            except Exception:  # noqa: BLE001
                pass
            if not success:
                state = "cancelled" if stop_event.is_set() else "failed"
                with self._login_lock:
                    if self._login_state.get("state") != "success":
                        self._login_state["state"] = state
                        self._login_state["error"] = error or "登录未完成"
                        self._login_state["message"] = None
                        self._login_state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
            with self._login_lock:
                if self._login_process is process:
                    self._login_process = None
