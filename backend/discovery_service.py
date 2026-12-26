from __future__ import annotations

import logging
from typing import Any

from .auth import AuthService
from .database import Database
from .errors import AppError, NotAuthenticatedError, PixivError
from .pixiv_client import normalize_work
from .timeutil import local_date, local_datetime_text

logger = logging.getLogger(__name__)

SEARCH_ORDERS = ("date_d", "popular_d", "popular_male_d", "popular_female_d", "date")
SEARCH_MODES = ("all", "safe", "r18")
SEARCH_TYPES = ("s_tag", "s_tc")


class DiscoveryService:
    def __init__(self, db: Database, auth: AuthService) -> None:
        self.db = db
        self.auth = auth

    def _normalize_items(self, raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        library = self.db.library_map()
        active = self.db.active_job_map()
        result: list[dict[str, Any]] = []
        for index, raw in enumerate(raw_items, 1):
            work = normalize_work(raw)
            work["index"] = index
            date_utc = str(work.get("date_utc") or "")
            work["date_local"] = local_date(date_utc) if date_utc else ""
            work["datetime_local"] = local_datetime_text(date_utc) if date_utc else ""
            saved = library.get(int(work["id"]))
            running = active.get(int(work["id"]))
            work["is_downloaded"] = bool(saved)
            work["library_folder"] = str(saved.get("folder") or "") if saved else None
            work["active_job_id"] = str(running.get("id")) if running else None
            work["active_job_status"] = str(running.get("status")) if running else None
            result.append(work)
        return result

    def search_works(
        self,
        query: str,
        *,
        page: int = 1,
        order: str = "date_d",
        mode: str = "all",
        search_mode: str = "s_tag",
    ) -> dict[str, Any]:
        keyword = (query or "").strip()
        if not keyword:
            raise AppError("请输入搜索关键词", code="invalid_search")
        if len(keyword) > 100:
            raise AppError("搜索关键词过长", code="invalid_search")
        if page < 1 or page > 500:
            raise AppError("搜索页码超出范围", code="invalid_search_page")
        if order not in SEARCH_ORDERS:
            raise AppError("搜索排序方式无效", code="invalid_search_order")
        if mode not in SEARCH_MODES:
            raise AppError("搜索模式无效", code="invalid_search_mode")
        if search_mode not in SEARCH_TYPES:
            raise AppError("搜索范围无效", code="invalid_search_scope")
        status = self.auth.status()
        if mode == "r18" and not status.get("logged_in"):
            raise NotAuthenticatedError("使用 R-18 搜索需要先登录 Pixiv")
        client = self.auth.client()
        try:
            body = client.search_artworks(
                keyword,
                page=page,
                order=order,
                mode=mode,
                artwork_type="all",
                search_mode=search_mode,
            )
        finally:
            client.close()
        block = body.get("illustManga")
        if not isinstance(block, dict):
            raise PixivError("搜索接口返回格式异常")
        raw_items = block.get("data")
        if not isinstance(raw_items, list):
            raw_items = []
        items = self._normalize_items(
            [item for item in raw_items if isinstance(item, dict)]
        )
        related = body.get("relatedTags")
        if not isinstance(related, list):
            related = []
        try:
            total = int(block.get("total") or 0)
        except (TypeError, ValueError):
            total = 0
        try:
            last_page = int(block.get("lastPage") or page)
        except (TypeError, ValueError):
            last_page = page
        return {
            "query": keyword,
            "order": order,
            "mode": mode,
            "search_mode": search_mode,
            "page": page,
            "last_page": last_page,
            "total": total,
            "related_tags": [str(item) for item in related[:40]],
            "items": items,
        }

    def get_bookmarks(
        self,
        *,
        tag: str = "",
        page: int = 1,
        limit: int = 48,
    ) -> dict[str, Any]:
        status = self.auth.status()
        if not status.get("logged_in"):
            raise NotAuthenticatedError("查看收藏需要先登录 Pixiv")
        user = status.get("user") or {}
        try:
            account_id = int(user.get("id") or 0)
        except (TypeError, ValueError):
            account_id = 0
        if not account_id:
            raise NotAuthenticatedError("无法识别当前 Pixiv 账号")
        if page < 1:
            raise AppError("收藏页码无效", code="invalid_bookmark_page")
        page_limit = max(1, min(100, int(limit)))
        offset = (page - 1) * page_limit
        client = self.auth.client()
        try:
            body = client.user_bookmarks(
                account_id,
                tag=(tag or "").strip(),
                offset=offset,
                limit=page_limit,
            )
        finally:
            client.close()
        raw_works = body.get("works")
        if not isinstance(raw_works, list):
            raw_works = []
        items = self._normalize_items(
            [item for item in raw_works if isinstance(item, dict)]
        )
        try:
            total = int(body.get("total") or 0)
        except (TypeError, ValueError):
            total = 0
        raw_tags = body.get("bookmarkTags")
        tags: list[dict[str, Any]] = []
        if isinstance(raw_tags, list):
            for item in raw_tags:
                if isinstance(item, dict):
                    tags.append(
                        {
                            "tag": str(item.get("tag") or ""),
                            "count": int(item.get("count") or 0),
                        }
                    )
        return {
            "account_id": account_id,
            "tag": (tag or "").strip(),
            "page": page,
            "page_size": page_limit,
            "total": total,
            "has_next": offset + len(items) < total,
            "tags": tags,
            "items": items,
        }
