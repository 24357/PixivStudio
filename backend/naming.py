from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .config import DEFAULT_LIBRARY_ROOT
from .timeutil import local_date, local_datetime_text

INVALID_FILENAME_RE = re.compile(r"[<>:\"/\\|?*\x00-\x1f]")
RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def sanitize_component(value: Any, max_len: int = 100) -> str:
    text = str(value or "")
    text = INVALID_FILENAME_RE.sub("_", text)
    text = re.sub(r"\s+", " ", text).strip().rstrip(" .")
    if len(text) > max_len:
        text = text[:max_len].rstrip(" .")
    if not text:
        text = "_"
    upper = text.split(".", 1)[0].upper()
    if upper in RESERVED_NAMES:
        text = "_" + text
    return text


def author_folder_name(author_id: int, author_name: str) -> str:
    name = sanitize_component(author_name, max_len=60)
    return sanitize_component(f"{author_id}_{name}", max_len=80)


def render_work_folder(
    template: str,
    work: dict[str, Any],
    author: dict[str, Any],
    index: int,
) -> str:
    date_value = local_date(str(work.get("date_utc") or "")) if work.get("date_utc") else ""
    values = {
        "date": date_value,
        "datetime": local_datetime_text(str(work.get("date_utc") or "")) if work.get("date_utc") else "",
        "title": sanitize_component(work.get("title") or "", max_len=60),
        "id": str(work.get("id") or ""),
        "index": f"{int(index):03d}" if index else "",
        "author_id": str(work.get("author_id") or author.get("id") or ""),
        "author_name": sanitize_component(author.get("name") or work.get("author_name") or "", max_len=60),
        "pages": str(work.get("page_count") or ""),
        "r18": "R18" if int(work.get("x_restrict") or 0) > 0 else "SFW",
    }
    rendered = template
    for token, value in values.items():
        rendered = rendered.replace("{" + token + "}", value)
    return sanitize_component(rendered, max_len=120)


def build_work_folder(
    settings: dict[str, Any],
    work: dict[str, Any],
    author: dict[str, Any],
    index: int,
) -> Path:
    root = Path(str(settings.get("library_root") or DEFAULT_LIBRARY_ROOT))
    name = render_work_folder(
        str(settings.get("work_folder_template") or "{date}_{title}_{id}"),
        work,
        author,
        index,
    )
    if settings.get("author_subfolder", True):
        return root / author_folder_name(
            int(work.get("author_id") or author.get("id") or 0),
            str(author.get("name") or work.get("author_name") or "author"),
        ) / name
    return root / name


def safe_image_filename(url: str, fallback: str, max_len: int = 80) -> str:
    raw = ""
    try:
        raw = unquote(Path(urlparse(url).path).name)
    except Exception:
        raw = ""
    candidate = sanitize_component(raw, max_len=max_len)
    if not raw or candidate == "_":
        candidate = sanitize_component(fallback, max_len=max_len)
    path = Path(candidate)
    suffix = path.suffix
    stem = path.stem
    if len(candidate) > max_len:
        keep = max(1, max_len - len(suffix))
        candidate = stem[:keep].rstrip(" .") + suffix
    return candidate
