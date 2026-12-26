from __future__ import annotations

import logging
import os
import socket
import threading
import time
from typing import Any
from urllib.parse import quote, urlparse

import requests

from .config import load_settings
from .timeutil import now_iso

logger = logging.getLogger(__name__)

TEST_URL = "https://www.pixiv.net/robots.txt"
CONFIG_TTL = 8.0
DETECT_INTERVAL = 10.0
PIXIV_TEST_INTERVAL = 300.0
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36"
)

MODE_LABELS = {
    "auto": "自动检测",
    "direct": "直接连接",
    "manual": "手动代理",
}
SOURCE_LABELS = {
    "system": "系统代理",
    "environment": "环境变量代理",
    "manual": "手动代理",
    "direct": "直连",
}


def normalize_proxy_url(value: Any) -> str | None:
    """Normalize a user/system proxy value to http(s)://host:port.

    Raises ValueError for unsupported schemes or malformed values.
    """
    text = str(value or "").strip()
    if not text:
        return None
    if "://" not in text:
        text = "http://" + text
    parsed = urlparse(text)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise ValueError("只支持 HTTP/HTTPS 代理，例如 http://127.0.0.1:7897")
    host = parsed.hostname
    if not host:
        raise ValueError("代理地址缺少主机名")
    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("代理端口无效") from exc
    if not 1 <= port <= 65535:
        raise ValueError("代理端口无效")
    host_part = f"[{host}]" if ":" in host else host
    auth = ""
    if parsed.username:
        username = quote(parsed.username, safe="")
        password = quote(parsed.password or "", safe="")
        auth = f"{username}:{password}@"
    return f"{scheme}://{auth}{host_part}:{port}"


def proxy_proxies(proxy_url: str | None) -> dict[str, str]:
    if not proxy_url:
        return {}
    return {"http": proxy_url, "https": proxy_url}


def _tcp_reachable(proxy_url: str | None, timeout: float = 0.6) -> bool:
    if not proxy_url:
        return False
    try:
        parsed = urlparse(proxy_url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((parsed.hostname or "", port), timeout=timeout):
            return True
    except OSError:
        return False


def _environment_proxy() -> str | None:
    values = {str(key).lower(): str(value) for key, value in os.environ.items()}
    for key in ("https_proxy", "all_proxy", "http_proxy"):
        value = values.get(key)
        if not value:
            continue
        try:
            return normalize_proxy_url(value)
        except ValueError:
            logger.warning("Ignoring invalid %s value", key)
    return None


def _parse_windows_proxy_server(server: str) -> str | None:
    text = (server or "").strip()
    if not text:
        return None
    if "=" not in text:
        value = text
    else:
        entries: dict[str, str] = {}
        for part in text.split(";"):
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            entries[key.strip().lower()] = value.strip()
        value = entries.get("https") or entries.get("http") or ""
    if not value:
        return None
    try:
        return normalize_proxy_url(value)
    except ValueError:
        return None


def _system_proxy() -> dict[str, Any]:
    result: dict[str, Any] = {
        "enabled": False,
        "server": "",
        "url": None,
        "auto_config_url": None,
    }
    if os.name != "nt":
        return result
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        ) as key:
            def read(name: str) -> Any:
                try:
                    return winreg.QueryValueEx(key, name)[0]
                except FileNotFoundError:
                    return None

            enabled = int(read("ProxyEnable") or 0) != 0
            server = str(read("ProxyServer") or "")
            auto_config = read("AutoConfigURL")
            result["enabled"] = enabled
            result["server"] = server
            result["url"] = _parse_windows_proxy_server(server)
            result["auto_config_url"] = str(auto_config) if auto_config else None
    except Exception:
        logger.debug("Unable to read Windows proxy settings", exc_info=True)
    return result


def _test_pixiv(proxy_url: str | None, timeout: float = 5.0) -> bool:
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.get(
            TEST_URL,
            headers={"User-Agent": UA, "Accept": "text/html,*/*"},
            proxies=proxy_proxies(proxy_url),
            timeout=(3.5, timeout),
        )
        return response.status_code < 500
    except requests.RequestException:
        return False
    finally:
        session.close()


class NetworkManager:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._test_lock = threading.Lock()
        self._status: dict[str, Any] = self._empty_status()
        self._proxies: dict[str, str] = {}
        self._active_proxy: str | None = None
        self._last_config_check = 0.0
        self._last_pixiv_test = 0.0
        self._route_changed = True
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    @staticmethod
    def _empty_status() -> dict[str, Any]:
        return {
            "mode": "auto",
            "mode_label": MODE_LABELS["auto"],
            "active_proxy": None,
            "source": "direct",
            "source_label": SOURCE_LABELS["direct"],
            "proxy_reachable": None,
            "pixiv_reachable": None,
            "checked_at": None,
            "pixiv_checked_at": None,
            "system_proxy_enabled": False,
            "system_proxy_url": None,
            "system_proxy_configured": False,
            "environment_proxy_url": None,
            "manual_proxy_url": None,
            "auto_config_url": None,
            "message": "正在检测网络…",
        }

    def _quick_detect_locked(self) -> None:
        settings = load_settings()
        mode = str(settings.get("proxy_mode") or "auto")
        if mode not in MODE_LABELS:
            mode = "auto"
        try:
            manual = normalize_proxy_url(settings.get("proxy_url"))
        except ValueError:
            manual = None
        env_proxy = _environment_proxy()
        system = _system_proxy()
        system_url = system.get("url")
        system_enabled = bool(system.get("enabled"))

        previous_route = (
            self._active_proxy,
            self._status.get("mode"),
            self._status.get("source"),
        )
        active: str | None = None
        source = "direct"
        proxy_reachable: bool | None = None

        if mode == "manual":
            if manual:
                active = manual
                source = "manual"
                proxy_reachable = _tcp_reachable(manual)
            else:
                source = "direct"
        elif mode == "direct":
            source = "direct"
        else:
            candidates: list[tuple[str, str]] = []
            if env_proxy:
                candidates.append(("environment", env_proxy))
            if system_enabled and system_url:
                candidates.append(("system", system_url))
            for label, candidate in candidates:
                if _tcp_reachable(candidate):
                    active = candidate
                    source = label
                    proxy_reachable = True
                    break
            if active is None:
                source = "direct"
                proxy_reachable = False if candidates else None

        self._active_proxy = active
        self._proxies = proxy_proxies(active)
        new_route = (active, mode, source)
        if new_route != previous_route:
            self._route_changed = True
            self._last_pixiv_test = 0.0
            self._status["pixiv_reachable"] = None
            self._status["pixiv_checked_at"] = None
        self._last_config_check = time.monotonic()
        self._status.update(
            {
                "mode": mode,
                "mode_label": MODE_LABELS[mode],
                "active_proxy": active,
                "source": source,
                "source_label": SOURCE_LABELS[source],
                "proxy_reachable": proxy_reachable,
                "checked_at": now_iso(),
                "system_proxy_enabled": system_enabled,
                "system_proxy_url": system_url,
                "system_proxy_configured": bool(system_url or system.get("server")),
                "environment_proxy_url": env_proxy,
                "manual_proxy_url": manual,
                "auto_config_url": system.get("auto_config_url"),
            }
        )
        if self._status.get("pixiv_reachable") is None:
            self._status["message"] = "正在检测 Pixiv 连通性…"
        else:
            self._status["message"] = self._compute_message_locked(
                bool(self._status.get("pixiv_reachable"))
            )
        logger.debug(
            "Proxy route: mode=%s source=%s active=%s sys_enabled=%s env=%s",
            mode,
            source,
            active,
            system_enabled,
            env_proxy,
        )

    def _compute_message_locked(self, ok: bool) -> str:
        source = str(self._status.get("source") or "direct")
        label = SOURCE_LABELS.get(source, "直连")
        mode = str(self._status.get("mode") or "auto")
        active = self._status.get("active_proxy")
        if active:
            if ok:
                return f"已通过{label}访问 Pixiv"
            if self._status.get("proxy_reachable") is False:
                return f"{label}不可用，无法访问 Pixiv"
            return f"{label}可用，但通过它访问 Pixiv 失败"
        if ok:
            if mode == "direct":
                return "直接连接 Pixiv 可用"
            return "未使用代理，直连 Pixiv 可用"
        if mode == "direct":
            return "当前为直接连接，但访问 Pixiv 失败"
        if self._status.get("system_proxy_enabled") and not self._status.get("system_proxy_url"):
            return "系统代理已启用但地址无法识别，直连 Pixiv 失败"
        if self._status.get("system_proxy_enabled") or self._status.get("environment_proxy_url"):
            return "代理不可用或已关闭，直连 Pixiv 失败"
        if mode == "manual":
            return "未填写有效的 HTTP 代理，直连 Pixiv 失败"
        return "未检测到可用代理，直连 Pixiv 失败"

    def _ensure_config_fresh_locked(self) -> None:
        if (
            self._status.get("checked_at") is None
            or time.monotonic() - self._last_config_check > CONFIG_TTL
        ):
            self._quick_detect_locked()

    def test_connectivity(self) -> dict[str, Any]:
        with self._test_lock:
            with self._lock:
                self._ensure_config_fresh_locked()
                proxy = self._active_proxy
                route = (
                    self._active_proxy,
                    self._status.get("mode"),
                    self._status.get("source"),
                )
            ok = _test_pixiv(proxy)
            with self._lock:
                current_route = (
                    self._active_proxy,
                    self._status.get("mode"),
                    self._status.get("source"),
                )
                self._last_pixiv_test = time.monotonic()
                if route == current_route:
                    self._status["pixiv_reachable"] = ok
                    self._status["pixiv_checked_at"] = now_iso()
                    self._status["message"] = self._compute_message_locked(ok)
                    self._route_changed = False
                else:
                    self._route_changed = True
                return dict(self._status)

    def refresh(self) -> dict[str, Any]:
        with self._lock:
            self._quick_detect_locked()
        return self.test_connectivity()

    def invalidate(self) -> None:
        with self._lock:
            self._last_config_check = 0.0
            self._route_changed = True

    def get_proxies(self) -> dict[str, str]:
        with self._lock:
            self._ensure_config_fresh_locked()
            return dict(self._proxies)

    def active_proxy(self) -> str | None:
        with self._lock:
            self._ensure_config_fresh_locked()
            return self._active_proxy

    def status(self) -> dict[str, Any]:
        with self._lock:
            self._ensure_config_fresh_locked()
            return dict(self._status)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="pixivstudio-network",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2)
        self._thread = None

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                with self._lock:
                    self._quick_detect_locked()
                    now = time.monotonic()
                    need_test = (
                        self._route_changed
                        or self._last_pixiv_test == 0.0
                        or now - self._last_pixiv_test >= PIXIV_TEST_INTERVAL
                    )
                if need_test:
                    self.test_connectivity()
            except Exception:
                logger.exception("Network detection failed")
            self._stop_event.wait(DETECT_INTERVAL)


class ProxyAwareSession(requests.Session):
    """Requests session that selects the latest detected proxy per request."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.trust_env = False

    def request(self, method: str, url: str, *args: Any, **kwargs: Any) -> requests.Response:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if "proxies" not in kwargs and hostname not in {"127.0.0.1", "localhost", "::1"}:
            kwargs["proxies"] = manager.get_proxies()
        return super().request(method, url, *args, **kwargs)


manager = NetworkManager()
