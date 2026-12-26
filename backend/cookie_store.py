from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from .security import seal, unseal

logger = logging.getLogger(__name__)


def normalize_cookie(cookie: dict[str, Any]) -> dict[str, Any] | None:
    name = str(cookie.get("name") or "").strip()
    domain = str(cookie.get("domain") or "").strip().lower()
    if not name or not domain:
        return None
    if not (domain == "pixiv.net" or domain.endswith(".pixiv.net")):
        return None
    value = cookie.get("value")
    if value is None:
        value = ""
    expires = cookie.get("expires")
    try:
        expires = float(expires) if expires is not None else None
    except (TypeError, ValueError):
        expires = None
    if expires is not None and expires <= 0:
        expires = None
    return {
        "name": name,
        "value": str(value),
        "domain": domain,
        "path": str(cookie.get("path") or "/"),
        "secure": bool(cookie.get("secure", False)),
        "http_only": bool(cookie.get("httpOnly", cookie.get("http_only", False))),
        "expires": expires,
    }


def normalize_cookies(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for cookie in cookies or []:
        normalized = normalize_cookie(cookie)
        if normalized is None:
            continue
        key = (normalized["name"], normalized["domain"], normalized["path"])
        if key in seen:
            continue
        seen.add(key)
        result.append(normalized)
    return result


def is_expired(cookie: dict[str, Any]) -> bool:
    expires = cookie.get("expires")
    return expires is not None and expires <= time.time()


def cookie_to_requests(cookies: list[dict[str, Any]]):
    import requests.cookies

    jar = requests.cookies.RequestsCookieJar()
    for cookie in cookies:
        if is_expired(cookie):
            continue
        jar.set(
            cookie["name"],
            cookie["value"],
            domain=cookie["domain"],
            path=cookie["path"],
        )
    return jar


def has_phpsessid(cookies: list[dict[str, Any]]) -> bool:
    return any(
        cookie.get("name") == "PHPSESSID" and cookie.get("value")
        for cookie in cookies
    )


class CookieStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            raw = unseal(self.path.read_bytes())
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict):
                data = data.get("cookies", [])
            if not isinstance(data, list):
                return []
            return normalize_cookies(data)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Unable to read cookie store: %s", exc)
            return []

    def save(self, cookies: list[dict[str, Any]]) -> None:
        normalized = normalize_cookies(cookies)
        payload = json.dumps({"cookies": normalized}, ensure_ascii=False).encode("utf-8")
        encrypted = seal(payload)
        temp = self.path.with_name(self.path.name + ".tmp")
        temp.write_bytes(encrypted)
        os.replace(temp, self.path)

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
