from __future__ import annotations

import logging
import random
import time
from typing import Any
from urllib.parse import quote

import requests

from .cookie_store import cookie_to_requests
from .errors import AppError, PixivError
from .network import ProxyAwareSession
from .timeutil import to_utc_iso

logger = logging.getLogger(__name__)

BASE_URL = "https://www.pixiv.net"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/138.0.0.0 Safari/537.36"
)
DEFAULT_REFERER = "https://www.pixiv.net/"
NO_PROFILE_IMAGE = "https://s.pximg.net/common/images/no_profile_s.png"


def normalize_tags(raw: Any) -> list[str]:
    tags: list[str] = []
    if not isinstance(raw, list):
        return tags
    for item in raw:
        if isinstance(item, dict):
            value = item.get("tag")
        else:
            value = item
        if value is None:
            continue
        text = str(value).strip()
        if text:
            tags.append(text)
    return tags


def normalize_work(raw: dict[str, Any]) -> dict[str, Any]:
    work_id = int(raw.get("id") or 0)
    urls = raw.get("urls") if isinstance(raw.get("urls"), dict) else {}
    thumb = (
        raw.get("url")
        or urls.get("thumb")
        or urls.get("small")
        or urls.get("mini")
        or ""
    )
    try:
        author_id = int(raw.get("userId") or 0)
    except (TypeError, ValueError):
        author_id = 0
    try:
        date_utc = to_utc_iso(str(raw.get("createDate") or ""))
    except Exception:
        date_utc = str(raw.get("createDate") or "")
    return {
        "id": work_id,
        "author_id": author_id,
        "author_name": str(raw.get("userName") or ""),
        "title": str(raw.get("title") or ""),
        "date_utc": date_utc,
        "page_count": int(raw.get("pageCount") or 0),
        "x_restrict": int(raw.get("xRestrict") or 0),
        "illust_type": int(raw.get("illustType") or 0),
        "ai_type": int(raw.get("aiType") or 0),
        "thumb_url": str(thumb),
        "tags": normalize_tags(raw.get("tags")),
        "is_masked": bool(raw.get("isMasked")),
        "width": int(raw.get("width") or 0),
        "height": int(raw.get("height") or 0),
    }


def normalize_illust_detail(raw: dict[str, Any]) -> dict[str, Any]:
    work = normalize_work(raw)
    urls = raw.get("urls") if isinstance(raw.get("urls"), dict) else {}
    work["urls"] = {
        key: str(urls.get(key) or "")
        for key in ("mini", "thumb", "small", "regular", "original")
    }
    work["description"] = str(raw.get("description") or "")
    work["thumb_url"] = work["thumb_url"] or work["urls"].get("thumb") or work["urls"].get("small") or ""
    return work


class PixivClient:
    def __init__(self, cookies: list[dict[str, Any]] | None = None) -> None:
        self.session = ProxyAwareSession()
        self.session.cookies = cookie_to_requests(cookies or [])
        self.session.headers.update(
            {
                "User-Agent": UA,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                "Referer": DEFAULT_REFERER,
            }
        )

    def close(self) -> None:
        self.session.close()

    def _get_json(
        self,
        endpoint: str,
        *,
        params: Any = None,
        referer: str = DEFAULT_REFERER,
        retries: int = 4,
    ) -> dict[str, Any]:
        url = endpoint if endpoint.startswith("http") else BASE_URL + endpoint
        last_error = ""
        for attempt in range(1, retries + 1):
            try:
                response = self.session.get(
                    url,
                    params=params,
                    headers={"Referer": referer},
                    timeout=(15, 60),
                )
            except requests.RequestException as exc:
                last_error = f"网络错误：{exc}"
            else:
                if response.status_code == 200:
                    try:
                        data = response.json()
                    except ValueError:
                        last_error = "Pixiv 返回了非 JSON 内容，可能触发了验证页面"
                    else:
                        if not data.get("error"):
                            return data
                        message = str(data.get("message") or "Pixiv API 返回错误")
                        lowered = message.lower()
                        if "rate" in lowered or "limit" in lowered or "频繁" in message:
                            raise AppError(
                                "Pixiv 请求过于频繁，请稍后重试",
                                code="rate_limited",
                                status_code=429,
                            )
                        if response.status_code == 404:
                            raise AppError(
                                "作品或作者不存在，或者已经删除",
                                code="not_found",
                                status_code=404,
                            )
                        raise PixivError(f"Pixiv 返回错误：{message}")
                elif response.status_code == 429:
                    last_error = "请求过于频繁（HTTP 429）"
                elif response.status_code in (500, 502, 503, 504):
                    last_error = f"Pixiv 服务暂时不可用（HTTP {response.status_code}）"
                elif response.status_code in (401, 403):
                    raise AppError(
                        "Pixiv 登录状态无效或没有权限访问该内容，请重新登录",
                        code="not_authenticated",
                        status_code=401,
                    )
                elif response.status_code == 404:
                    raise AppError(
                        "作品或作者不存在，或者已经删除",
                        code="not_found",
                        status_code=404,
                    )
                else:
                    last_error = f"HTTP {response.status_code}"
            if attempt < retries:
                time.sleep(min(30, 1.5 * (2 ** (attempt - 1))) + random.random())
        raise PixivError(last_error or "Pixiv 请求失败")

    def self_info(self) -> dict[str, Any] | None:
        data = self._get_json("/ajax/user/self", params={"lang": "zh"})
        user_data = data.get("userData")
        return user_data if isinstance(user_data, dict) else None

    def profile_top(self, author_id: int) -> dict[str, Any]:
        data = self._get_json(
            f"/ajax/user/{author_id}/profile/top",
            params={"lang": "zh"},
            referer=f"https://www.pixiv.net/users/{author_id}",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("作者资料接口返回格式异常")
        return body

    def all_work_ids(self, author_id: int) -> list[int]:
        data = self._get_json(
            f"/ajax/user/{author_id}/profile/all",
            params={"lang": "zh"},
            referer=f"https://www.pixiv.net/users/{author_id}",
        )
        body = data.get("body") or {}
        ids: list[int] = []
        for section in ("illusts", "manga"):
            values = body.get(section) or {}
            if isinstance(values, dict):
                for key in values:
                    if str(key).isdigit():
                        ids.append(int(key))
        return sorted(set(ids), reverse=True)

    def works_batch(
        self, author_id: int, work_ids: list[int], chunk_size: int = 48
    ) -> dict[int, dict[str, Any]]:
        result: dict[int, dict[str, Any]] = {}
        for start in range(0, len(work_ids), chunk_size):
            chunk = work_ids[start:start + chunk_size]
            params = [("ids[]", str(work_id)) for work_id in chunk]
            data = self._get_json(
                f"/ajax/user/{author_id}/illusts",
                params=params,
                referer=f"https://www.pixiv.net/users/{author_id}/artworks",
            )
            body = data.get("body")
            if not isinstance(body, dict):
                continue
            for key, value in body.items():
                if str(key).isdigit() and isinstance(value, dict):
                    result[int(key)] = value
        return result

    def illust_detail(self, work_id: int) -> dict[str, Any]:
        data = self._get_json(
            f"/ajax/illust/{work_id}",
            params={"lang": "zh"},
            referer=f"https://www.pixiv.net/artworks/{work_id}",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("作品详情接口返回格式异常")
        return body

    def illust_pages(self, work_id: int) -> list[dict[str, Any]]:
        data = self._get_json(
            f"/ajax/illust/{work_id}/pages",
            params={"lang": "zh"},
            referer=f"https://www.pixiv.net/artworks/{work_id}",
        )
        body = data.get("body")
        if not isinstance(body, list):
            raise PixivError("作品页面接口返回格式异常")
        return body

    def ugoira_meta(self, work_id: int) -> dict[str, Any]:
        data = self._get_json(
            f"/ajax/illust/{work_id}/ugoira_meta",
            params={"lang": "zh"},
            referer=f"https://www.pixiv.net/artworks/{work_id}",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("动图信息接口返回格式异常")
        return body

    def following_users(self, user_id: int, offset: int = 0, limit: int = 50) -> dict[str, Any]:
        data = self._get_json(
            f"/ajax/user/{user_id}/following",
            params={
                "offset": offset,
                "limit": limit,
                "rest": "show",
                "lang": "zh",
            },
            referer=f"https://www.pixiv.net/users/{user_id}/following",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("关注列表接口返回格式异常")
        return body

    def ranking(
        self,
        mode: str,
        content: str,
        page: int = 1,
        date: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "mode": mode,
            "content": content,
            "p": page,
            "format": "json",
        }
        if date:
            params["date"] = date
        data = self._get_json(
            "/ranking.php",
            params=params,
            referer="https://www.pixiv.net/ranking.php",
        )
        if not isinstance(data.get("contents"), list):
            raise PixivError("排行榜接口返回格式异常")
        return data

    def novel_ranking(
        self,
        mode: str,
        page: int = 1,
        date: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"mode": mode, "p": page, "lang": "zh"}
        if date:
            params["date"] = date
        data = self._get_json(
            "/ajax/ranking/novel",
            params=params,
            referer="https://www.pixiv.net/novel/ranking.php",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("小说排行榜接口返回格式异常")
        return body

    def search_artworks(
        self,
        keyword: str,
        *,
        page: int = 1,
        order: str = "date_d",
        mode: str = "all",
        artwork_type: str = "all",
        search_mode: str = "s_tag",
    ) -> dict[str, Any]:
        encoded = quote(keyword, safe="")
        data = self._get_json(
            f"/ajax/search/artworks/{encoded}",
            params={
                "word": keyword,
                "order": order,
                "mode": mode,
                "p": page,
                "s_mode": search_mode,
                "type": artwork_type,
                "lang": "zh",
            },
            referer="https://www.pixiv.net/",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("搜索接口返回格式异常")
        return body

    def user_bookmarks(
        self,
        user_id: int,
        *,
        tag: str = "",
        offset: int = 0,
        limit: int = 48,
    ) -> dict[str, Any]:
        data = self._get_json(
            f"/ajax/user/{user_id}/illusts/bookmarks",
            params={
                "tag": tag,
                "offset": offset,
                "limit": limit,
                "rest": "show",
                "lang": "zh",
            },
            referer=f"https://www.pixiv.net/users/{user_id}/bookmarks/artworks",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("收藏接口返回格式异常")
        return body

    def follow_latest(self, *, page: int = 1, mode: str = "all") -> dict[str, Any]:
        data = self._get_json(
            "/ajax/follow_latest/illust",
            params={"lang": "zh", "mode": mode, "p": page},
            referer="https://www.pixiv.net/bookmark_new_illust.php",
        )
        body = data.get("body")
        if not isinstance(body, dict):
            raise PixivError("关注动态接口返回格式异常")
        return body


def profile_from_top(
    author_id: int, body: dict[str, Any]
) -> dict[str, Any]:
    extra = body.get("extraData") if isinstance(body.get("extraData"), dict) else {}
    meta = extra.get("meta") if isinstance(extra.get("meta"), dict) else {}
    ogp = meta.get("ogp") if isinstance(meta.get("ogp"), dict) else {}
    twitter = extra.get("twitter") if isinstance(extra.get("twitter"), dict) else {}

    name = (
        ogp.get("title")
        or meta.get("title")
        or ""
    )
    description = (
        twitter.get("description")
        or ogp.get("description")
        or ""
    )
    avatar = ""
    for section in ("illusts", "manga"):
        values = body.get(section)
        if not isinstance(values, dict):
            continue
        for work in values.values():
            if not isinstance(work, dict):
                continue
            if not name:
                name = str(work.get("userName") or "")
            candidate = str(work.get("profileImageUrl") or "")
            if candidate and not avatar:
                avatar = candidate
            if name and avatar:
                break
        if name and avatar:
            break
    return {
        "id": author_id,
        "name": str(name or f"作者 {author_id}"),
        "avatar_url": avatar or NO_PROFILE_IMAGE,
        "description": str(description),
    }
