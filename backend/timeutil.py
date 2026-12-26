from __future__ import annotations

from datetime import datetime, timedelta, timezone

CN_TZ = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    result = datetime.fromisoformat(str(value))
    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)
    return result


def to_utc_iso(value: str) -> str:
    return parse_iso(value).astimezone(timezone.utc).isoformat(timespec="seconds")


def local_datetime(value: str) -> datetime:
    return parse_iso(value).astimezone(CN_TZ)


def local_date(value: str) -> str:
    return local_datetime(value).strftime("%Y-%m-%d")


def local_datetime_text(value: str) -> str:
    return local_datetime(value).strftime("%Y-%m-%d_%H-%M")

