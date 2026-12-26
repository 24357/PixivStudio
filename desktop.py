#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ctypes
import json
import logging
import os
import socket
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Any

import uvicorn

from backend import runtime
from backend.config import (
    APP_NAME,
    APP_VERSION,
    ASSETS_DIR,
    DATA_DIR,
    load_settings,
)
from backend.main import configure_logging, create_app

logger = logging.getLogger(__name__)

WINDOW_STATE_PATH = DATA_DIR / "window_state.json"
DEFAULT_WIDTH = 1460
DEFAULT_HEIGHT = 940
MIN_WIDTH = 960
MIN_HEIGHT = 560

# Win32 constants
GWL_STYLE = -16
WS_MAXIMIZEBOX = 0x00010000
SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9
SW_MAXIMIZE = 3
WM_CLOSE = 0x0010
WM_SYSCOMMAND = 0x0112
SC_MINIMIZE = 0xF020
SC_MAXIMIZE = 0xF030
SC_RESTORE = 0xF120
MONITOR_DEFAULTTONEAREST = 2

if os.name == "nt":
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("rcNormalPosition", wintypes.RECT),
    ]


def _show_message(text: str, *, error: bool = False) -> None:
    if os.name == "nt":
        icon = 0x10 if error else 0x40
        try:
            user32.MessageBoxW(None, text, APP_NAME, icon)
        except Exception:
            pass
    else:
        print(text, file=sys.stderr)


def _confirm_message(text: str, *, title: str = APP_NAME) -> bool:
    if os.name != "nt":
        return True
    try:
        # MB_YESNO | MB_ICONWARNING
        return user32.MessageBoxW(None, text, title, 0x34) == 6
    except Exception:
        return False


def _set_dpi_aware() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def _thread_name() -> str:
    return threading.current_thread().name


def _single_instance() -> Any:
    if os.name != "nt":
        return object()
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    create_mutex.restype = ctypes.c_void_p
    handle = create_mutex(None, False, r"Local\PixivStudio.SingleInstance")
    already_exists = kernel32.GetLastError() == 183
    if already_exists:
        return None
    return handle


def _find_main_window() -> int:
    if os.name != "nt":
        return 0
    found = 0
    enum_proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd: int, _lparam: int) -> bool:
        nonlocal found
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0 or length > 256:
            return True
        buffer = ctypes.create_unicode_buffer(length + 2)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        if buffer.value == APP_NAME:
            found = int(hwnd)
            return False
        return True

    user32.EnumWindows(enum_proc(callback), 0)
    return found


def _bring_window_to_front(hwnd: int) -> None:
    if not hwnd:
        return
    if not user32.IsWindowVisible(hwnd):
        user32.ShowWindow(hwnd, SW_SHOW)
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    try:
        user32.SetForegroundWindow(hwnd)
    except Exception:
        # Windows may reject foreground activation from a background process.
        # A synthetic Alt press is a pragmatic fallback.
        try:
            user32.keybd_event(0x12, 0, 0, 0)
            user32.keybd_event(0x12, 0, 2, 0)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass


def _activate_existing_instance() -> bool:
    deadline = time.time() + 5
    while time.time() < deadline:
        hwnd = _find_main_window()
        if hwnd:
            _bring_window_to_front(hwnd)
            return True
        time.sleep(0.2)
    return False


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _system_scale() -> float:
    if os.name != "nt":
        return 1.0
    try:
        dpi = user32.GetDpiForSystem()
        if dpi:
            return float(dpi) / 96.0
    except Exception:
        pass
    return 1.0


def _load_window_state() -> dict[str, Any]:
    state: dict[str, Any] = {
        "x": None,
        "y": None,
        "width": DEFAULT_WIDTH,
        "height": DEFAULT_HEIGHT,
        "maximized": False,
    }
    if WINDOW_STATE_PATH.exists():
        try:
            raw = json.loads(WINDOW_STATE_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for key in ("x", "y", "width", "height"):
                    if isinstance(raw.get(key), (int, float)):
                        state[key] = int(raw[key])
                state["maximized"] = bool(raw.get("maximized"))
        except Exception:
            logger.exception("Unable to read window state")
    state["width"] = max(MIN_WIDTH, min(6000, int(state["width"] or DEFAULT_WIDTH)))
    state["height"] = max(MIN_HEIGHT, min(6000, int(state["height"] or DEFAULT_HEIGHT)))
    if not isinstance(state.get("x"), int):
        state["x"] = None
    if not isinstance(state.get("y"), int):
        state["y"] = None
    if os.name == "nt":
        try:
            scale = _system_scale()
            vx = user32.GetSystemMetrics(76)
            vy = user32.GetSystemMetrics(77)
            vw = user32.GetSystemMetrics(78)
            vh = user32.GetSystemMetrics(79)
            if vw > 0 and vh > 0:
                vx, vy = vx / scale, vy / scale
                vw, vh = vw / scale, vh / scale
                state["width"] = min(state["width"], int(vw))
                state["height"] = min(state["height"], int(vh))
                if state["x"] is not None and state["y"] is not None:
                    x = int(state["x"])
                    y = int(state["y"])
                    if (
                        x + state["width"] < vx + 160
                        or x > vx + vw - 160
                        or y + 80 < vy
                        or y > vy + vh - 100
                    ):
                        state["x"] = None
                        state["y"] = None
        except Exception:
            pass
    return state


def _saved_window_state(state: dict[str, Any]) -> None:
    try:
        temp = WINDOW_STATE_PATH.with_name(WINDOW_STATE_PATH.name + ".tmp")
        temp.write_text(
            json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        os.replace(temp, WINDOW_STATE_PATH)
    except Exception:
        logger.exception("Unable to save window state")


class DesktopBridge:
    def __init__(self, window_state: dict[str, Any]) -> None:
        self._window: Any = None
        self._hwnd: int = 0
        self._initial_state = dict(window_state)
        self._tray: Any = None
        self._tray_available = False
        self._tray_hint_shown = False
        self._frontend_ready = False
        self._allow_close = False
        self._hidden = False
        self._maximized = bool(window_state.get("maximized"))
        self._lock = threading.RLock()
        self._save_timer: threading.Timer | None = None
        self._shutdown = False
        self._last_notify: dict[str, float] = {}

    # ------------------------------------------------------------- setup
    def bind(self, window: Any) -> None:
        self._window = window

    def gallery_memory(self, idle: bool) -> dict:
        from backend import gallery_sources
        level = "Low" if idle else "Normal"
        native = self._window.native
        result = {"released":0,"level":"unsupported"}
        def apply():
            try:
                from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel
                core = native.browser.webview.CoreWebView2
                core.MemoryUsageTargetLevel = getattr(CoreWebView2MemoryUsageTargetLevel,level)
                result["level"] = str(core.MemoryUsageTargetLevel)
            except Exception as exc:
                logger.info("WebView memory mode unavailable (%s)",type(exc).__name__)
        if not self._shutdown:
            try:
                from System import Action
                native.Invoke(Action(apply))
            except Exception:
                logger.info("WebView memory adjustment skipped")
        if idle and not self._shutdown:
            result["released"] = gallery_sources.release_idle()
        logger.info("Gallery memory mode %s released %d",result["level"],result["released"])
        return result

    def set_hwnd(self, hwnd: int) -> None:
        self._hwnd = int(hwnd)
        self._maximized = bool(user32.IsZoomed(self._hwnd)) if os.name == "nt" else bool(self._maximized)

    def _window_handle(self) -> int:
        if self._hwnd:
            return self._hwnd
        try:
            hwnd = int(self._window.native.Handle.ToInt64())
            self._hwnd = hwnd
            return hwnd
        except Exception:
            return 0

    # ------------------------------------------------------------ tray
    def start_tray(self) -> None:
        if os.name != "nt":
            return
        if self._tray is not None:
            return
        try:
            import pystray
            from PIL import Image

            image = Image.open(ASSETS_DIR / "icon.ico").convert("RGBA")
            menu = pystray.Menu(
                pystray.MenuItem("显示主窗口", self._tray_show, default=True),
                pystray.MenuItem("暂停全部下载", self._tray_pause),
                pystray.MenuItem("继续全部下载", self._tray_resume),
                pystray.MenuItem("打开下载目录", self._tray_open_folder),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出", self._tray_exit),
            )
            icon = pystray.Icon("PixivStudio", image, APP_NAME, menu)
            icon.run_detached()
            self._tray = icon
            self._tray_available = True
            logger.info("System tray started")
        except Exception:
            logger.exception("Unable to start system tray")
            self._tray = None
            self._tray_available = False

    def _tray_show(self, icon=None, item=None) -> None:
        self.show_window()

    def _tray_pause(self, icon=None, item=None) -> None:
        try:
            runtime.downloads.pause_all()
        except Exception:
            logger.exception("Tray pause failed")

    def _tray_resume(self, icon=None, item=None) -> None:
        try:
            runtime.downloads.resume_all()
        except Exception:
            logger.exception("Tray resume failed")

    def _tray_open_folder(self, icon=None, item=None) -> None:
        try:
            root = str(load_settings().get("library_root") or "")
            if root and os.path.isdir(root):
                os.startfile(root)  # type: ignore[attr-defined]
            elif root:
                os.startfile(str(Path(root).parent))  # type: ignore[attr-defined]
        except Exception:
            logger.exception("Unable to open download folder from tray")

    def _tray_exit(self, icon=None, item=None) -> None:
        count = 0
        try:
            count = int(runtime.db.active_job_count())
        except Exception:
            pass
        if count > 0:
            message = (
                f"当前有 {count} 个下载任务在运行。\n\n"
                "直接退出会中断下载；下次启动应用时未完成任务会自动恢复。\n\n"
                "确定现在退出吗？"
            )
            if not _confirm_message(message, title=APP_NAME):
                return
        self.exit_app()

    def notify(self, title: str, message: str) -> None:
        try:
            if not load_settings().get("notifications_enabled", True):
                return
        except Exception:
            pass
        tray = self._tray
        if tray is None:
            return
        key = f"{title}|{message}"
        now = time.time()
        with self._lock:
            if now - self._last_notify.get(key, 0) < 2:
                return
            self._last_notify[key] = now
        try:
            tray.notify(message, title)
        except Exception:
            logger.exception("Unable to send desktop notification")

    def shutdown(self) -> None:
        with self._lock:
            self._shutdown = True
            if self._save_timer is not None:
                self._save_timer.cancel()
                self._save_timer = None
        tray = self._tray
        self._tray = None
        self._tray_available = False
        if tray is not None:
            try:
                tray.stop()
            except Exception:
                logger.exception("Unable to stop tray icon")

    # ------------------------------------------------------------ geometry
    def _scale(self) -> float:
        if os.name != "nt" or not self._hwnd:
            return 1.0
        try:
            dpi = user32.GetDpiForWindow(self._hwnd)
            if dpi:
                return float(dpi) / 96.0
        except Exception:
            pass
        return 1.0

    def _schedule_geometry_save(self) -> None:
        with self._lock:
            if self._shutdown:
                return
            if self._save_timer is not None:
                self._save_timer.cancel()
            timer = threading.Timer(0.4, self._persist_geometry)
            timer.daemon = True
            self._save_timer = timer
            timer.start()

    def _persist_geometry(self) -> None:
        if os.name != "nt":
            return
        hwnd = self._window_handle()
        if not hwnd:
            return
        try:
            if user32.IsIconic(hwnd):
                return
            maximized = bool(user32.IsZoomed(hwnd))
            if maximized:
                placement = WINDOWPLACEMENT()
                placement.length = ctypes.sizeof(WINDOWPLACEMENT)
                if not user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
                    return
                rect = placement.rcNormalPosition
            else:
                rect = wintypes.RECT()
                if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    return
            scale = self._scale()
            state = {
                "x": int(round(rect.left / scale)),
                "y": int(round(rect.top / scale)),
                "width": max(MIN_WIDTH, int(round((rect.right - rect.left) / scale))),
                "height": max(MIN_HEIGHT, int(round((rect.bottom - rect.top) / scale))),
                "maximized": maximized,
            }
            with self._lock:
                if self._shutdown:
                    return
            _saved_window_state(state)
        except Exception:
            logger.exception("Unable to persist window geometry")

    def _bounds(self) -> dict[str, Any] | None:
        if os.name != "nt":
            return None
        hwnd = self._window_handle()
        if not hwnd:
            return None
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return None
        scale = self._scale()
        return {
            "x": rect.left / scale,
            "y": rect.top / scale,
            "width": (rect.right - rect.left) / scale,
            "height": (rect.bottom - rect.top) / scale,
            "scale": scale,
            "maximized": bool(user32.IsZoomed(hwnd)),
        }

    # ------------------------------------------------------------ JS API
    def desktop_ready(self) -> bool:
        self._frontend_ready = True
        return True

    def get_desktop_info(self) -> dict[str, Any]:
        return {
            "tray_available": self._tray_available,
            "maximized": bool(os.name == "nt" and self._hwnd and user32.IsZoomed(self._hwnd)),
        }

    def apply_initial_geometry(self) -> None:
        """Apply saved outer bounds exactly.

        pywebview's width/height create window parameters can be reduced by the
        WinForms/DWM frame even for frameless windows. Applying the saved outer
        rect once the native window exists keeps the geometry stable across
        restarts.
        """
        if os.name != "nt" or not self._hwnd:
            return
        state = self._initial_state
        try:
            width = max(MIN_WIDTH, int(state.get("width") or DEFAULT_WIDTH))
            height = max(MIN_HEIGHT, int(state.get("height") or DEFAULT_HEIGHT))
            x = state.get("x")
            y = state.get("y")
            scale = self._scale()
            if not isinstance(x, int) or not isinstance(y, int):
                rect = wintypes.RECT()
                if user32.GetWindowRect(self._hwnd, ctypes.byref(rect)):
                    x = int(round(rect.left / scale))
                    y = int(round(rect.top / scale))
                else:
                    x, y = 0, 0
            # Fit the restored window to the nearest monitor's usable area.
            bounds = wintypes.RECT(round(x * scale), round(y * scale),
                                   round((x + width) * scale), round((y + height) * scale))
            class MonitorInfo(ctypes.Structure):
                _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                            ("work", wintypes.RECT), ("flags", wintypes.DWORD)]
            info = MonitorInfo()
            info.size = ctypes.sizeof(info)
            user32.MonitorFromRect.restype = wintypes.HANDLE
            monitor = user32.MonitorFromRect(ctypes.byref(bounds), 2)
            if monitor and user32.GetMonitorInfoW(wintypes.HANDLE(monitor), ctypes.byref(info)):
                area = info.work
                width = min(width, int((area.right - area.left) / scale))
                height = min(height, int((area.bottom - area.top) / scale))
                x = max(area.left / scale, min(x, area.right / scale - width))
                y = max(area.top / scale, min(y, area.bottom / scale - height))
            user32.SetWindowPos(
                self._hwnd,
                0,
                int(round(x * scale)),
                int(round(y * scale)),
                int(round(width * scale)),
                int(round(height * scale)),
                0x0004 | 0x0010,
            )
            self._maximized = bool(state.get("maximized"))
            if self._maximized:
                user32.ShowWindow(self._hwnd, SW_MAXIMIZE)
            self._schedule_geometry_save()
        except Exception:
            logger.exception("Unable to apply saved window geometry")

    def minimize(self) -> bool:
        hwnd = self._window_handle()
        if hwnd:
            user32.ShowWindow(hwnd, SW_MINIMIZE)
            return True
        return False

    def toggle_maximize(self) -> bool:
        hwnd = self._window_handle()
        if not hwnd:
            return False
        if user32.IsZoomed(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
            maximized = False
        else:
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
            maximized = True
        self._maximized = maximized
        self._schedule_geometry_save()
        return maximized

    def is_maximized(self) -> bool:
        hwnd = self._window_handle()
        if hwnd:
            return bool(user32.IsZoomed(hwnd))
        return self._maximized

    def get_window_bounds(self) -> dict[str, Any] | None:
        return self._bounds()

    def set_window_bounds(self, x: float, y: float, width: float, height: float) -> dict[str, Any] | None:
        if os.name != "nt":
            return None
        hwnd = self._window_handle()
        if not hwnd:
            return None
        try:
            width = max(MIN_WIDTH, float(width))
            height = max(MIN_HEIGHT, float(height))
            scale = self._scale()
            user32.SetWindowPos(
                hwnd,
                0,
                int(round(float(x) * scale)),
                int(round(float(y) * scale)),
                int(round(width * scale)),
                int(round(height * scale)),
                0x0004 | 0x0010,
            )
        except Exception:
            logger.exception("Unable to resize window")
            return None
        self._schedule_geometry_save()
        return self._bounds()

    def hide_to_tray(self) -> bool:
        if not self._tray_available:
            return False
        hwnd = self._window_handle()
        if not hwnd:
            return False
        self._persist_geometry()
        self._maximized = bool(user32.IsZoomed(hwnd))
        self._hidden = True
        user32.ShowWindow(hwnd, SW_HIDE)
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.notify("Pixiv Studio", "已最小化到系统托盘，点击托盘图标可以恢复。")
        return True

    def exit_app(self) -> bool:
        with self._lock:
            self._allow_close = True
        self._persist_geometry()
        # Let the JS API call finish and return its value before destroying the
        # WebView2. Otherwise pywebview's bridge logs an ObjectDisposedException
        # while it tries to deliver the return value to an already-closed webview.
        timer = threading.Timer(0.18, self._perform_exit)
        timer.daemon = True
        timer.start()
        return True

    def _perform_exit(self) -> None:
        hwnd = self._window_handle()
        if hwnd:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            return
        try:
            if self._window is not None:
                self._window.destroy()
        except Exception:
            logger.exception("Unable to close window")

    def notify_user(self, title: str, message: str) -> None:
        self.notify(str(title), str(message))

    def tray_available(self) -> bool:
        return self._tray_available

    # ------------------------------------------------------------ window events
    def show_window(self) -> None:
        if os.name != "nt":
            return
        hwnd = self._window_handle()
        if not hwnd:
            return
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        else:
            user32.ShowWindow(hwnd, SW_SHOW)
        if self._maximized and not user32.IsZoomed(hwnd):
            user32.ShowWindow(hwnd, SW_MAXIMIZE)
        self._hidden = False
        _bring_window_to_front(hwnd)

    def _on_maximized(self) -> None:
        self._maximized = True
        self._schedule_geometry_save()

    def _on_restored(self) -> None:
        self._maximized = bool(self._window_handle() and user32.IsZoomed(self._window_handle()))
        self._schedule_geometry_save()

    def _dispatch_close_request(self) -> None:
        try:
            if (
                not self._frontend_ready
                or self._window is None
                or self._allow_close
                or self._shutdown
            ):
                return
            hwnd = self._window_handle()
            if hwnd and user32.IsIconic(hwnd):
                user32.ShowWindow(hwnd, SW_RESTORE)
            _bring_window_to_front(hwnd)
            self._window.evaluate_js(
                "window.dispatchEvent(new CustomEvent('pixivstudio:request-close'))"
            )
        except Exception:
            logger.exception("Unable to dispatch close request")

    def _on_closing(self) -> bool:
        if self._allow_close:
            return True
        if not self._frontend_ready:
            return True
        threading.Thread(
            target=self._dispatch_close_request,
            name="pixivstudio-close-prompt",
            daemon=True,
        ).start()
        return False


def _start_server(port: int):
    app = create_app()
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        log_level="warning",
        access_log=False,
        log_config=None,
        loop="asyncio",
        http="h11",
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="pixivstudio-api", daemon=True)
    thread.start()
    deadline = time.time() + 20
    while time.time() < deadline:
        if getattr(server, "started", False):
            return server, thread
        if not thread.is_alive():
            break
        time.sleep(0.05)
    raise RuntimeError("本地服务没有在预期时间内启动")


def _startup_hint(exc: Exception, stage: str) -> str:
    text = str(exc).lower()
    if isinstance(exc, PermissionError):
        return "无法访问所需文件。请检查当前用户对应用数据目录的读写权限。"
    if isinstance(exc, OSError) and (exc.errno == 28 or getattr(exc, "winerror", 0) == 112):
        return "磁盘空间不足，请释放空间后重新打开。"
    if "webview2" in text or "edgechromium" in text:
        return "请安装或修复 Microsoft Edge WebView2 运行库，再重新打开。"
    if stage == "启动本地服务":
        return "本地服务未就绪。请关闭残留的 Pixiv Studio 窗口后重试，检查本机回环网络和日志。"
    if stage == "显示窗口":
        return "请重试。若仍然空白，请检查 Microsoft Edge WebView2 运行库。"
    return "请检查程序文件是否完整、数据目录是否可写。无需删除图库或重置账号。"


def main() -> int:
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--debug", action="store_true", help="启用 WebView 调试")
    args = parser.parse_args()

    instance = _single_instance()
    if instance is None:
        if not _activate_existing_instance():
            _show_message("Pixiv Studio 已经在运行，但窗口暂时无法唤出，请稍后再试。")
        return 0

    server = None
    bridge = None
    stage = "读取本地环境"
    try:
        configure_logging()
        logger.info("Starting %s v%s", APP_NAME, APP_VERSION)
        _set_dpi_aware()
        import webview

        window_state = _load_window_state()
        bridge = DesktopBridge(window_state)
        runtime.desktop = bridge
        stage = "启动本地服务"
        port = _free_port()
        server, thread = _start_server(port)
        url = f"http://127.0.0.1:{port}/"
        logger.info("Local UI is available at %s", url)

        stage = "显示窗口"
        bridge.start_tray()
        window = webview.create_window(
            APP_NAME,
            url=url,
            width=window_state["width"],
            height=window_state["height"],
            x=window_state.get("x"),
            y=window_state.get("y"),
            min_size=(MIN_WIDTH, MIN_HEIGHT),
            maximized=bool(window_state.get("maximized")),
            frameless=True,
            easy_drag=False,
            background_color="#F4F5F8",
            text_select=True,
            js_api=bridge,
        )
        bridge.bind(window)
        window.events.closing += bridge._on_closing
        window.events.maximized += bridge._on_maximized
        window.events.restored += bridge._on_restored
        window.events.resized += bridge._schedule_geometry_save
        window.events.moved += bridge._schedule_geometry_save

        subscriptions=[]
        def listen_session():
            from Microsoft.Win32 import SystemEvents, SessionSwitchEventHandler
            def on_switch(sender, event):
                action={"SessionLock":"session_lock","SessionUnlock":"session_unlock"}.get(str(event.Reason))
                if action:
                    try:runtime.rotation.execute(action)
                    except Exception:logger.warning("Wallpaper session protection pending")
            handler=SessionSwitchEventHandler(on_switch)
            SystemEvents.SessionSwitch += handler
            subscriptions.append(handler)
            runtime.rotation.session_ready=True
            logger.info("Session lock listener ready")

        def after_start() -> None:
            try:
                window.events.shown.wait(15)
                hwnd = int(window.native.Handle.ToInt64())
                bridge.set_hwnd(hwnd)
                bridge._maximized = bool(user32.IsZoomed(hwnd))
                bridge.apply_initial_geometry()
                try:
                    from System import Action
                    window.native.Invoke(Action(listen_session))
                except Exception:
                    logger.exception("Session lock protection unavailable")
            except Exception:
                logger.exception("Unable to bind native window handle")

        icon = ASSETS_DIR / "icon.ico"
        webview.start(
            after_start,
            icon=str(icon) if icon.is_file() else None,
            gui="edgechromium",
            debug=args.debug,
            private_mode=True,
        )
        return 0
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to start Pixiv Studio")
        _show_message(
            f"Pixiv Studio 在“{stage}”时遇到问题。\n\n"
            f"{_startup_hint(exc, stage)}\n\n"
            f"错误类型　{type(exc).__name__}\n日志位置　{DATA_DIR / 'logs' / 'app.log'}",
            error=True,
        )
        return 1
    finally:
        try:
            if locals().get("subscriptions"):
                try:
                    from Microsoft.Win32 import SystemEvents
                    SystemEvents.SessionSwitch -= subscriptions.pop()
                except Exception:logger.info("Session listener already closed")
            runtime.rotation.shutdown()
        except Exception:
            logger.exception("Original desktop restoration pending")
        if bridge is not None:
            bridge._persist_geometry()
            bridge.shutdown()
            runtime.desktop = None
        if server is not None:
            server.should_exit = True


if __name__ == "__main__":
    sys.exit(main())
