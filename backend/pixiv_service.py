from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone
from typing import Any

from .database import Database
from .errors import AppError, NotAuthenticatedError, PixivError
from .pixiv_client import (
    NO_PROFILE_IMAGE,
    PixivClient,
    normalize_illust_detail,
    normalize_work,
    profile_from_top,
)
from .timeutil import local_date, local_datetime_text, now_iso, parse_iso
from .auth import AuthService

logger = logging.getLogger(__name__)

USER_URL_RE = re.compile(r"/users/(\d+)")
ARTWORK_URL_RE = re.compile(r"/artworks/(\d+)")
RAW_ID_RE = re.compile(r"^\s*(\d+)\s*$")


class PixivService:
    def __init__(self, db: Database, auth: AuthService) -> None:
        self.db = db
        self.auth = auth

    # ------------------------------------------------------------- author APIs

    @staticmethod
    def parse_author_input(text: str) -> tuple[str, int]:
        value = (text or "").strip()
        match = USER_URL_RE.search(value)
        if match:
            return "user", int(match.group(1))
        match = ARTWORK_URL_RE.search(value)
        if match:
            return "artwork", int(match.group(1))
        match = RAW_ID_RE.match(value)
        if match:
            return "id", int(match.group(1))
        raise AppError(
            "无法识别输入，请输入 Pixiv 作者 ID，或作者主页/作品页链接",
            code="invalid_author_input",
        )

    def resolve_author_input(self, text: str) -> dict[str, Any]:
        kind, value = self.parse_author_input(text)
        if kind in ("user", "id"):
            return {"author_id": value, "input_type": kind}
        client = self.auth.client()
        try:
            detail = client.illust_detail(value)
        finally:
            client.close()
        author_id = int(detail.get("userId") or 0)
        if not author_id:
            raise AppError("无法从作品链接中识别作者", code="invalid_author_input")
        return {"author_id": author_id, "input_type": "artwork", "work_id": value}

    # ---------------------------------------------------------- following APIs

    @staticmethod
    def _following_cache_is_fresh(cached: dict[str, Any], max_age_seconds: int = 600) -> bool:
        try:
            fetched_at = parse_iso(str(cached.get("fetched_at") or ""))
        except (ValueError, TypeError):
            return False
        age = (datetime.now(timezone.utc) - fetched_at).total_seconds()
        return 0 <= age < max_age_seconds

    @staticmethod
    def _normalize_following_user(raw: dict[str, Any]) -> dict[str, Any]:
        user_id = int(raw.get("userId") or 0)
        latest_works: list[dict[str, Any]] = []
        raw_works = raw.get("illusts")
        if isinstance(raw_works, list):
            for item in raw_works:
                if not isinstance(item, dict):
                    continue
                try:
                    work = normalize_work(item)
                except Exception:  # noqa: BLE001
                    continue
                date_utc = str(work.get("date_utc") or "")
                latest_works.append(
                    {
                        "id": int(work["id"]),
                        "title": str(work.get("title") or ""),
                        "date_utc": date_utc,
                        "date_local": local_date(date_utc) if date_utc else "",
                        "page_count": int(work.get("page_count") or 0),
                        "x_restrict": int(work.get("x_restrict") or 0),
                        "ai_type": int(work.get("ai_type") or 0),
                        "thumb_url": str(work.get("thumb_url") or ""),
                    }
                )
                if len(latest_works) >= 3:
                    break
        return {
            "id": user_id,
            "name": str(raw.get("userName") or f"作者 {user_id}"),
            "pixiv_id": str(raw.get("pixivId") or ""),
            "avatar_url": str(
                raw.get("profileImageUrl")
                or raw.get("profileImageSmallUrl")
                or NO_PROFILE_IMAGE
            ),
            "comment": str(raw.get("userComment") or ""),
            "premium": bool(raw.get("premium")),
            "mutual": bool(raw.get("followed")),
            "is_blocking": bool(raw.get("isBlocking")),
            "latest_works": latest_works,
        }

    def get_following(self, refresh: bool = False) -> dict[str, Any]:
        status = self.auth.status()
        if not status.get("logged_in"):
            raise NotAuthenticatedError("查看关注列表需要先登录 Pixiv")
        user = status.get("user") or {}
        try:
            account_id = int(user.get("id") or 0)
        except (TypeError, ValueError):
            account_id = 0
        if not account_id:
            client = self.auth.client()
            try:
                user_data = client.self_info()
            finally:
                client.close()
            if not user_data:
                raise NotAuthenticatedError("查看关注列表需要先登录 Pixiv")
            account_id = int(user_data.get("id") or 0)
        if not account_id:
            raise NotAuthenticatedError("无法识别当前 Pixiv 账号")

        cache_key = f"following:{account_id}"
        cached = self.db.get_cache(cache_key)
        if (
            not refresh
            and isinstance(cached, dict)
            and self._following_cache_is_fresh(cached)
        ):
            return {**cached, "cached": True}

        client = self.auth.client()
        try:
            users: list[dict[str, Any]] = []
            total = 0
            offset = 0
            seen: set[int] = set()
            for _ in range(100):
                body = client.following_users(account_id, offset=offset, limit=50)
                page = body.get("users")
                try:
                    total = max(total, int(body.get("total") or 0))
                except (TypeError, ValueError):
                    pass
                if not isinstance(page, list) or not page:
                    break
                for raw in page:
                    if not isinstance(raw, dict):
                        continue
                    try:
                        user_id = int(raw.get("userId") or 0)
                    except (TypeError, ValueError):
                        continue
                    if not user_id or user_id in seen:
                        continue
                    seen.add(user_id)
                    users.append(self._normalize_following_user(raw))
                offset += len(page)
                if total and offset >= total:
                    break
                if len(page) < 50 and not total:
                    break
                time.sleep(0.15)
            result = {
                "account_id": account_id,
                "total": total or len(users),
                "users": users,
                "fetched_at": now_iso(),
                "cached": False,
            }
            self.db.set_cache(
                cache_key,
                {
                    "account_id": result["account_id"],
                    "total": result["total"],
                    "users": result["users"],
                    "fetched_at": result["fetched_at"],
                },
            )
            return result
        finally:
            client.close()

    def get_author(self, author_id: int, refresh: bool = False) -> dict[str, Any]:
        auth_status = self.auth.status()
        logged_in = bool(auth_status.get("logged_in"))
        cached_author = self.db.get_author(author_id)
        cached_works = self.db.get_works_by_author(author_id)
        should_refresh = (
            refresh
            or cached_author is None
            or not cached_works
            or (logged_in and int(cached_author.get("auth_level") or 0) < 1)
        )
        if should_refresh:
            self._refresh_author(author_id, logged_in)
            cached_author = self.db.get_author(author_id)
            cached_works = self.db.get_works_by_author(author_id)
        if cached_author is None:
            raise AppError("作者信息不存在", code="not_found", status_code=404)

        visible_works = cached_works
        if not logged_in:
            visible_works = [
                work for work in visible_works if int(work.get("x_restrict") or 0) == 0
            ]
        visible_works = sorted(
            visible_works,
            key=lambda work: (str(work.get("date_utc") or ""), int(work.get("id") or 0)),
            reverse=True,
        )
        active_jobs = self.db.active_job_map()
        library_map = self.db.library_map()
        works = []
        for index, work in enumerate(visible_works, 1):
            item = self._serialize_work(work, index)
            library_item = library_map.get(int(work["id"]))
            item["is_downloaded"] = library_item is not None
            item["library_folder"] = (
                str(library_item.get("folder") or "") if library_item else None
            )
            active = active_jobs.get(int(work["id"]))
            item["active_job_id"] = active.get("id") if active else None
            item["active_job_status"] = active.get("status") if active else None
            works.append(item)

        author = {
            "id": int(cached_author["id"]),
            "name": str(cached_author.get("name") or f"作者 {author_id}"),
            "avatar_url": str(cached_author.get("avatar_url") or NO_PROFILE_IMAGE),
            "description": str(cached_author.get("description") or ""),
            "works_count": len(works),
            "r18_count": sum(1 for work in visible_works if int(work.get("x_restrict") or 0) > 0),
            "total_pages": sum(int(work.get("page_count") or 0) for work in visible_works),
            "fetched_at": str(cached_author.get("fetched_at") or ""),
            "auth_level": int(cached_author.get("auth_level") or 0),
        }
        return {
            "author": author,
            "works": works,
            "logged_in": logged_in,
            "warning": auth_status.get("warning"),
            "discovered_work_count": len(cached_works),
        }

    def _refresh_author(self, author_id: int, logged_in: bool) -> None:
        client = self.auth.client()
        try:
            top_body = client.profile_top(author_id)
            all_ids = client.all_work_ids(author_id)
            batch = client.works_batch(author_id, all_ids)
            top_raw: dict[int, dict[str, Any]] = {}
            for section in ("illusts", "manga"):
                values = top_body.get(section)
                if isinstance(values, dict):
                    for key, value in values.items():
                        if str(key).isdigit() and isinstance(value, dict):
                            top_raw[int(key)] = value
            works: list[dict[str, Any]] = []
            for work_id in all_ids:
                raw = batch.get(work_id) or top_raw.get(work_id)
                if raw is None:
                    try:
                        raw = client.illust_detail(work_id)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Unable to load work %s: %s", work_id, exc)
                        continue
                work = normalize_work(raw)
                if not work["author_id"]:
                    work["author_id"] = author_id
                works.append(work)
            profile = profile_from_top(author_id, top_body)
            if not profile["name"] and works:
                profile["name"] = works[0].get("author_name") or profile["name"]
            if not profile["avatar_url"]:
                profile["avatar_url"] = NO_PROFILE_IMAGE
            self.db.save_author_cache(
                author_id,
                profile,
                works,
                auth_level=1 if logged_in else 0,
            )
        finally:
            client.close()

    # --------------------------------------------------------------- work APIs

    def get_work_detail(self, work_id: int) -> dict[str, Any]:
        auth_status = self.auth.status()
        logged_in = bool(auth_status.get("logged_in"))
        detail = self.db.get_cache(f"detail:{work_id}")
        if not isinstance(detail, dict):
            client = self.auth.client()
            try:
                raw = client.illust_detail(work_id)
            finally:
                client.close()
            detail = normalize_illust_detail(raw)
            self.db.set_cache(f"detail:{work_id}", detail)
            self.db.upsert_work(detail)
        if int(detail.get("x_restrict") or 0) > 0 and not logged_in:
            raise NotAuthenticatedError("查看该 R-18 作品需要先登录 Pixiv")
        library = self.db.get_library_item(work_id)
        active = self.db.find_active_job(work_id)
        return {
            **detail,
            "date_local": local_date(detail.get("date_utc") or "") if detail.get("date_utc") else "",
            "datetime_local": local_datetime_text(detail.get("date_utc") or "") if detail.get("date_utc") else "",
            "is_downloaded": bool(library),
            "folder": str(library.get("folder") or "") if library else None,
            "active_job_id": active.get("id") if active else None,
        }

    def get_work_pages(self, work_id: int) -> list[dict[str, Any]]:
        auth_status = self.auth.status()
        logged_in = bool(auth_status.get("logged_in"))
        # Check the cached detail first so R-18 content cannot be exposed when logged out.
        detail = self.db.get_cache(f"detail:{work_id}")
        if not isinstance(detail, dict):
            detail = self.get_work_detail(work_id)
        if isinstance(detail, dict) and int(detail.get("x_restrict") or 0) > 0 and not logged_in:
            raise NotAuthenticatedError("查看该 R-18 作品需要先登录 Pixiv")
        pages = self.db.get_cache(f"pages:{work_id}")
        if not isinstance(pages, list):
            client = self.auth.client()
            try:
                pages = client.illust_pages(work_id)
            finally:
                client.close()
            self.db.set_cache(f"pages:{work_id}", pages)
        if not isinstance(pages, list):
            raise PixivError("作品页面列表格式异常")
        return pages

    @staticmethod
    def _serialize_work(work: dict[str, Any], index: int) -> dict[str, Any]:
        date_utc = str(work.get("date_utc") or "")
        return {
            "id": int(work["id"]),
            "author_id": int(work.get("author_id") or 0),
            "author_name": str(work.get("author_name") or ""),
            "title": str(work.get("title") or ""),
            "date_utc": date_utc,
            "date_local": local_date(date_utc) if date_utc else "",
            "datetime_local": local_datetime_text(date_utc) if date_utc else "",
            "page_count": int(work.get("page_count") or 0),
            "x_restrict": int(work.get("x_restrict") or 0),
            "illust_type": int(work.get("illust_type") or 0),
            "ai_type": int(work.get("ai_type") or 0),
            "thumb_url": str(work.get("thumb_url") or ""),
            "tags": work.get("tags") or [],
            "is_masked": bool(work.get("is_masked")),
            "width": int(work.get("width") or 0),
            "height": int(work.get("height") or 0),
            "index": index,
        }

    def work_index(self, author_id: int, work_id: int) -> int:
        works = self.db.get_works_by_author(author_id)
        works.sort(
            key=lambda work: (str(work.get("date_utc") or ""), int(work.get("id") or 0)),
            reverse=True,
        )
        for index, work in enumerate(works, 1):
            if int(work["id"]) == work_id:
                return index
        return 0
