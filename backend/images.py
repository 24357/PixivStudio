from __future__ import annotations

import hashlib
import logging
import mimetypes
import os
import shutil
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlparse

import requests

from .config import IMAGE_CACHE_DIR
from .errors import AppError
from .network import ProxyAwareSession
from .pixiv_client import UA

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_HOSTS = {"i.pximg.net", "s.pximg.net"}
EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/avif": ".avif",
}


def _allowed_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    return (
        parsed.scheme == "https"
        and (parsed.hostname or "").lower() in ALLOWED_IMAGE_HOSTS
    )


class ImageCache:
    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or IMAGE_CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._session = ProxyAwareSession()
        self._session.headers.update(
            {
                "User-Agent": UA,
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
                "Referer": "https://www.pixiv.net/",
            }
        )

    def close(self) -> None:
        self._session.close()

    def _existing(self, digest: str) -> tuple[Path, str] | None:
        for media_type, extension in EXTENSIONS.items():
            candidate = self.cache_dir / digest[:2] / f"{digest}{extension}"
            if candidate.is_file() and candidate.stat().st_size > 0:
                return candidate, media_type
        return None

    def get_image(self, url: str) -> tuple[Path, str]:
        if not _allowed_url(url):
            raise AppError("不支持的图片地址", code="invalid_image_url", status_code=400)
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
        existing = self._existing(digest)
        if existing:
            return existing
        last_error = ""
        for attempt in range(3):
            try:
                response = self._session.get(
                    url,
                    stream=True,
                    timeout=(10, 90),
                    allow_redirects=True,
                )
                if response.status_code != 200:
                    last_error = f"HTTP {response.status_code}"
                    if response.status_code in (429, 500, 502, 503, 504):
                        try:
                            import time
                            time.sleep(1.5 * (attempt + 1))
                        except Exception:
                            pass
                        continue
                    break
                final_host = (urlparse(response.url).hostname or "").lower()
                if final_host not in ALLOWED_IMAGE_HOSTS:
                    response.close()
                    raise AppError("图片地址发生了不安全的重定向", code="invalid_image_url", status_code=400)
                content_type = str(response.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                extension = EXTENSIONS.get(content_type)
                if extension is None:
                    guessed = mimetypes.guess_extension(content_type) if content_type else None
                    extension = guessed if guessed in (".jpg", ".jpeg", ".png", ".webp", ".gif") else ".img"
                destination = self.cache_dir / digest[:2] / f"{digest}{extension}"
                destination.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    delete=False,
                    dir=str(destination.parent),
                    prefix=digest[:8] + "-",
                    suffix=".part",
                ) as temp:
                    for chunk in response.iter_content(131072):
                        if chunk:
                            temp.write(chunk)
                    temp_path = Path(temp.name)
                response.close()
                if temp_path.stat().st_size == 0:
                    temp_path.unlink(missing_ok=True)
                    last_error = "empty image response"
                    continue
                os.replace(temp_path, destination)
                media_type = content_type or "application/octet-stream"
                return destination, media_type
            except AppError:
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
        raise AppError(
            f"图片加载失败：{last_error or '未知错误'}",
            code="image_fetch_failed",
            status_code=502,
        )

    def info(self) -> dict[str, int]:
        files = [path for path in self.cache_dir.rglob("*") if path.is_file()]
        return {
            "files": len(files),
            "bytes": sum(path.stat().st_size for path in files),
        }

    def clear(self) -> dict[str, int]:
        with self._lock:
            removed_files = 0
            removed_bytes = 0
            for path in list(self.cache_dir.rglob("*")):
                if path.is_file():
                    try:
                        removed_bytes += path.stat().st_size
                        path.unlink()
                        removed_files += 1
                    except OSError:
                        pass
            for path in sorted(self.cache_dir.rglob("*"), reverse=True):
                if path.is_dir():
                    try:
                        shutil.rmtree(path, ignore_errors=True)
                    except OSError:
                        pass
        return {"files": removed_files, "bytes": removed_bytes}
