from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from .auth import AuthService
from .database import Database
from .errors import AppError, NotAuthenticatedError, PixivError
from .pixiv_client import NO_PROFILE_IMAGE, normalize_tags
from .timeutil import local_date, now_iso, parse_iso

logger = logging.getLogger(__name__)

PERIODS = ("day", "week", "month")
CONTENTS = ("all", "illust", "ugoira", "manga", "novel")
SPECIALS = ("general", "rookie", "original", "ai", "male", "female")

_ILLUSTRATION_PERIOD_MODE = {"day": "daily", "week": "weekly", "month": "monthly"}
_R18_PERIOD_MODE = {"day": "daily_r18", "week": "weekly_r18"}
_NOVEL_SPECIAL_MODE = {
    "rookie": "rookie",
    "original": "weekly_original",
    "ai": "weekly_ai",
    "male": "male",
    "female": "female",
}
_ILLUSTRATION_SPECIAL_MODE = {
    "original": "original",
    "ai": "daily_ai",
    "male": "male",
    "female": "female",
}


class RankingService:
    def __init__(self, db: Database, auth: AuthService) -> None:
        self.db = db
        self.auth = auth

    @staticmethod
    def _normalize_date(value: str | None) -> str | None:
        if not value:
            return None
        normalized = re.sub(r"[-/]", "", str(value).strip())
        if not re.fullmatch(r"\d{8}", normalized):
            raise AppError("日期格式不正确，应为 YYYYMMDD", code="invalid_ranking_date")
        try:
            datetime.strptime(normalized, "%Y%m%d")
        except ValueError as exc:
            raise AppError("日期无效", code="invalid_ranking_date") from exc
        return normalized

    @staticmethod
    def _resolve_endpoint(
        period: str,
        content: str,
        special: str,
        r18: bool,
        date: str | None,
    ) -> tuple[str, str, str]:
        if period not in PERIODS:
            raise AppError("排行榜时间范围无效", code="invalid_ranking_period")
        if content not in CONTENTS:
            raise AppError("排行榜分类无效", code="invalid_ranking_content")
        if special not in SPECIALS:
            raise AppError("排行榜类型无效", code="invalid_ranking_special")
        if date and special != "general":
            raise AppError(
                "特别榜暂不支持历史日期回看", code="ranking_date_unsupported"
            )
        if r18 and special != "general":
            raise AppError("R-18 榜不与特别榜叠加", code="invalid_ranking_combo")
        if r18 and period == "month":
            raise AppError("Pixiv 当前没有 R-18 月榜", code="invalid_ranking_combo")
        if content == "novel":
            if r18:
                return _R18_PERIOD_MODE[period], content, special
            if special == "general":
                return _ILLUSTRATION_PERIOD_MODE[period], content, special
            return _NOVEL_SPECIAL_MODE[special], content, special

        if r18:
            mode = _R18_PERIOD_MODE[period]
        elif special == "general":
            mode = _ILLUSTRATION_PERIOD_MODE[period]
        elif special == "rookie":
            if content == "ugoira":
                raise AppError("Pixiv 没有动图新人榜", code="invalid_ranking_combo")
            mode = "rookie"
        else:
            if content != "all":
                raise AppError(
                    "原创、AI、男性向、女性向特别榜只提供综合分类",
                    code="invalid_ranking_combo",
                )
            mode = _ILLUSTRATION_SPECIAL_MODE[special]

        if period == "month" and content == "ugoira":
            raise AppError("Pixiv 当前没有动图月榜", code="invalid_ranking_combo")
        return mode, content, special

    @staticmethod
    def _cache_fresh(value: dict[str, Any], max_age: int) -> bool:
        try:
            fetched = parse_iso(str(value.get("fetched_at") or ""))
        except (TypeError, ValueError):
            return False
        age = (datetime.now(timezone.utc) - fetched).total_seconds()
        return 0 <= age < max_age

    @staticmethod
    def _timestamp_iso(value: Any) -> tuple[str, str]:
        try:
            moment = datetime.fromtimestamp(int(value), tz=timezone.utc)
        except (TypeError, ValueError, OSError):
            return "", ""
        iso = moment.isoformat(timespec="seconds")
        return iso, local_date(iso)

    @staticmethod
    def _novel_date(value: Any) -> tuple[str, str]:
        raw = str(value or "").strip()
        if not raw:
            return "", ""
        try:
            moment = datetime.strptime(raw[:16], "%Y-%m-%d %H:%M").replace(
                tzinfo=timezone(timedelta(hours=9))
            )
            iso = moment.astimezone(timezone.utc).isoformat(timespec="seconds")
            return iso, local_date(iso)
        except ValueError:
            return "", raw[:10]

    @staticmethod
    def _enrich(item: dict[str, Any], library: dict[int, dict], active: dict[int, dict]) -> None:
        work_id = int(item.get("id") or 0)
        if item.get("work_kind") == "novel":
            item["is_downloaded"] = False
            item["library_folder"] = None
            item["active_job_id"] = None
            item["active_job_status"] = None
            return
        saved = library.get(work_id)
        running = active.get(work_id)
        item["is_downloaded"] = bool(saved)
        item["library_folder"] = str(saved.get("folder") or "") if saved else None
        item["active_job_id"] = str(running.get("id")) if running else None
        item["active_job_status"] = str(running.get("status")) if running else None

    def _normalize_illustration(
        self, raw: dict[str, Any], special: str, r18: bool
    ) -> dict[str, Any]:
        work_id = int(raw.get("illust_id") or raw.get("id") or 0)
        content_type = raw.get("illust_content_type")
        if not isinstance(content_type, dict):
            content_type = {}
        x_restrict = 1 if r18 or int(content_type.get("sexual") or 0) > 0 else 0
        date_utc, date_local = self._timestamp_iso(raw.get("illust_upload_timestamp"))
        if not date_utc:
            date_utc, date_local = self._novel_date(raw.get("date"))
        author_id = int(raw.get("user_id") or 0)
        return {
            "id": work_id,
            "author_id": author_id,
            "author_name": str(raw.get("user_name") or ""),
            "author_avatar_url": str(raw.get("profile_img") or NO_PROFILE_IMAGE),
            "title": str(raw.get("title") or ""),
            "date_utc": date_utc,
            "date_local": date_local,
            "date_display": str(raw.get("date") or ""),
            "page_count": int(raw.get("illust_page_count") or 0),
            "x_restrict": x_restrict,
            "illust_type": int(raw.get("illust_type") or 0),
            "ai_type": 2 if special == "ai" else 0,
            "thumb_url": str(raw.get("url") or ""),
            "tags": normalize_tags(raw.get("tags")),
            "is_masked": bool(raw.get("is_masked")),
            "width": int(raw.get("width") or 0),
            "height": int(raw.get("height") or 0),
            "index": 0,
            "rank": int(raw.get("rank") or 0),
            "previous_rank": int(raw.get("yes_rank") or 0),
            "bookmark_count": int(raw.get("rating_count") or 0),
            "view_count": int(raw.get("view_count") or 0),
            "work_kind": "illust",
            "is_downloaded": False,
            "library_folder": None,
            "active_job_id": None,
            "active_job_status": None,
        }

    def _normalize_novel(self, raw: dict[str, Any]) -> dict[str, Any]:
        work_id = int(raw.get("id") or 0)
        author_id = int(raw.get("user_id") or 0)
        date_utc, date_local = self._novel_date(raw.get("create_date"))
        return {
            "id": work_id,
            "author_id": author_id,
            "author_name": str(raw.get("user_name") or ""),
            "author_avatar_url": str(raw.get("profile_img") or NO_PROFILE_IMAGE),
            "title": str(raw.get("title") or ""),
            "date_utc": date_utc,
            "date_local": date_local,
            "date_display": str(raw.get("create_date") or ""),
            "page_count": 0,
            "x_restrict": int(raw.get("x_restrict") or 0),
            "illust_type": 3,
            "ai_type": int(raw.get("ai_type") or 0),
            "thumb_url": str(raw.get("url") or ""),
            "tags": normalize_tags(raw.get("tag_a")),
            "is_masked": False,
            "width": 0,
            "height": 0,
            "index": 0,
            "rank": int(raw.get("rank") or 0),
            "previous_rank": 0,
            "bookmark_count": int(raw.get("bookmark_count") or 0),
            "view_count": 0,
            "work_kind": "novel",
            "is_downloaded": False,
            "library_folder": None,
            "active_job_id": None,
            "active_job_status": None,
            "character_count": int(raw.get("character_count") or 0),
            "word_count": int(raw.get("word_count") or 0),
            "reading_time": int(raw.get("reading_time") or 0),
            "series_title": str(raw.get("series_title") or ""),
        }

    def get_ranking(
        self,
        *,
        period: str,
        content: str,
        special: str,
        r18: bool,
        page: int,
        date: str | None = None,
        refresh: bool = False,
    ) -> dict[str, Any]:
        if page < 1 or page > 100:
            raise AppError("排行榜页码超出范围", code="invalid_ranking_page")
        normalized_date = self._normalize_date(date)
        mode, endpoint_content, normalized_special = self._resolve_endpoint(
            period, content, special, r18, normalized_date
        )
        status = self.auth.status()
        if r18 and not status.get("logged_in"):
            raise NotAuthenticatedError("查看 R-18 榜单需要先登录 Pixiv")
        account_id = 0
        try:
            account_id = int((status.get("user") or {}).get("id") or 0)
        except (TypeError, ValueError):
            account_id = 0
        cache_key = (
            f"ranking:v1:{endpoint_content}:{period}:{content}:{normalized_special}:"
            f"{1 if r18 else 0}:{normalized_date or ''}:{page}:{account_id if r18 else 0}"
        )
        cached = self.db.get_cache(cache_key)
        ttl = 6 * 60 * 60 if normalized_date else 10 * 60
        if not refresh and isinstance(cached, dict) and self._cache_fresh(cached, ttl):
            result = dict(cached)
            result["cached"] = True
            self._enrich_result(result)
            return result

        client = self.auth.client()
        try:
            if content == "novel":
                body = client.novel_ranking(mode, page=page, date=normalized_date)
                display = body.get("display_a")
                if not isinstance(display, dict):
                    raise PixivError("小说排行榜返回格式异常")
                raw_items = display.get("rank_a")
                if not isinstance(raw_items, list):
                    raw_items = []
                items = [self._normalize_novel(item) for item in raw_items if isinstance(item, dict)]
                title = str(display.get("title") or body.get("h_title") or "")
                data_date = str(body.get("date") or "")
                date_label = data_date
                if not date_label and (body.get("start") or body.get("end")):
                    date_label = f"{body.get('start') or ''} - {body.get('end') or ''}".strip(" -")
                next_raw = display.get("next")
                prev_raw = display.get("prev")
                rank_total = None
                result_date = normalized_date
            else:
                data = client.ranking(mode, endpoint_content, page=page, date=normalized_date)
                raw_items = data.get("contents")
                if not isinstance(raw_items, list):
                    raw_items = []
                items = [
                    self._normalize_illustration(item, normalized_special, r18)
                    for item in raw_items
                    if isinstance(item, dict)
                ]
                title = str(data.get("date_range_text") or "")
                data_date = str(data.get("date") or "")
                date_label = title or data_date
                next_raw = data.get("next")
                prev_raw = data.get("prev")
                try:
                    rank_total = int(data.get("rank_total") or 0) or None
                except (TypeError, ValueError):
                    rank_total = None
                result_date = data_date or normalized_date
        finally:
            client.close()

        library = self.db.library_map()
        active = self.db.active_job_map()
        for item in items:
            self._enrich(item, library, active)
        result = {
            "kind": "novel" if content == "novel" else "illustration",
            "period": period,
            "content": content,
            "special": normalized_special,
            "r18": bool(r18),
            "mode": mode,
            "title": title,
            "date": result_date,
            "date_label": date_label,
            "page": page,
            "previous_page": int(prev_raw) if isinstance(prev_raw, int) and prev_raw > 0 else None,
            "next_page": int(next_raw) if isinstance(next_raw, int) and next_raw > 0 else None,
            "rank_total": rank_total,
            "items": items,
            "fetched_at": now_iso(),
            "cached": False,
        }
        self.db.set_cache(
            cache_key,
            {key: value for key, value in result.items() if key != "cached"},
        )
        return result

    def _enrich_result(self, result: dict[str, Any]) -> None:
        library = self.db.library_map()
        active = self.db.active_job_map()
        items = result.get("items")
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    self._enrich(item, library, active)

    def capabilities(self) -> dict[str, Any]:
        return {
            "periods": [
                {"value": "day", "label": "今日"},
                {"value": "week", "label": "本周"},
                {"value": "month", "label": "本月"},
            ],
            "contents": [
                {"value": "all", "label": "综合"},
                {"value": "illust", "label": "插画"},
                {"value": "ugoira", "label": "动图"},
                {"value": "manga", "label": "漫画"},
                {"value": "novel", "label": "小说"},
            ],
            "specials": [
                {"value": "general", "label": "总榜"},
                {"value": "rookie", "label": "新人"},
                {"value": "original", "label": "原创"},
                {"value": "ai", "label": "AI生成"},
                {"value": "male", "label": "受男性欢迎"},
                {"value": "female", "label": "受女性欢迎"},
            ],
            "notes": [
                "Pixiv 当前没有官方年榜；本应用不提供伪造的年度榜单。",
                "R-18 榜需要登录；当前支持日榜和周榜，没有月榜。",
                "特别榜按 Pixiv 原始定义展示；原创、AI、男性向、女性向仅提供综合分类。",
                "动图榜和小说榜可以浏览，当前暂不支持直接下载。",
            ],
        }
