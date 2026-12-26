from __future__ import annotations

import logging
from datetime import datetime,timezone
import threading
import time
from typing import Any, Callable

from .auth import AuthService
from .config import load_settings
from .database import Database
from .errors import NotAuthenticatedError, PixivError
from .pixiv_client import normalize_work
from .timeutil import local_date, local_datetime_text, now_iso

logger = logging.getLogger(__name__)


class FeedService:
    def __init__(self, db: Database, auth: AuthService) -> None:
        self.db = db
        self.auth = auth
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.RLock()
        self._last_sync_attempt = 0.0
        self._auto_download_handler: Callable[[list[dict[str, Any]]], None] | None = None

    def set_auto_download_handler(
        self, handler: Callable[[list[dict[str, Any]]], None] | None
    ) -> None:
        self._auto_download_handler = handler

    # ------------------------------------------------------------ lifecycle

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop, name="pixiv-feed-scheduler", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _loop(self) -> None:
        while not self._stop_event.wait(5):
            try:
                settings = load_settings()
                interval = max(1, int(settings.get("feed_refresh_minutes") or 60)) * 60
                if time.time() - self._last_sync_attempt < interval:
                    continue
                status = self.auth.status()
                if not status.get("logged_in"):
                    # Retry at a modest pace after logging in.
                    self._last_sync_attempt = time.time() - interval + 60
                    continue
                self._last_sync_attempt = time.time()
                with self._lock:
                    self.sync(seed_if_empty=True, notify=True)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Feed background sync failed: %s", exc)

    # -------------------------------------------------------------- auth

    def _current_account(self, *, allow_missing: bool = False) -> tuple[int, dict[str, Any]]:
        status = self.auth.status()
        if not status.get("logged_in"):
            if allow_missing:
                return 0, status
            raise NotAuthenticatedError("查看关注动态需要先登录 Pixiv")
        user = status.get("user") or {}
        try:
            account_id = int(user.get("id") or 0)
        except (TypeError, ValueError):
            account_id = 0
        if not account_id:
            raise NotAuthenticatedError("无法识别当前 Pixiv 账号")
        return account_id, status

    # ------------------------------------------------------------- sync/fetch

    def _fetch_latest(self) -> list[dict[str, Any]]:
        client = self.auth.client()
        try:
            body = client.follow_latest(page=1, mode="all")
        finally:
            client.close()
        thumbnails = body.get("thumbnails")
        if not isinstance(thumbnails, dict):
            raise PixivError("关注动态接口返回格式异常")
        illust = thumbnails.get("illust")
        if isinstance(illust, dict):
            raw_items = illust.get("data")
        elif isinstance(illust, list):
            raw_items = illust
        else:
            raw_items = []
        if not isinstance(raw_items, list):
            raw_items = []
        works: list[dict[str, Any]] = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            work = normalize_work(raw)
            if not work.get("id"):
                continue
            works.append(work)
        return works

    def sync(self, *, seed_if_empty: bool = True, notify: bool = False) -> dict[str, Any]:
        account_id, _ = self._current_account()
        with self._lock:
            self._last_sync_attempt=time.time()
            works = self._fetch_latest()
            if self._current_account()[0]!=account_id:
                raise NotAuthenticatedError("账号已切换，请重新刷新")
            existing = self.db.feed_item_count(account_id)
            seeded = bool(seed_if_empty and existing == 0)
            new_count, new_items = self.db.upsert_feed_items(
                account_id, works, seed_read=seeded
            )
            self.db.set_cache(f"feed.synced.{account_id}",now_iso())
        if new_count > 0 and not seeded and notify:
            self._notify(f"发现 {new_count} 条关注作者的新作品")
        if new_count > 0 and not seeded:
            self._maybe_auto_download(new_items,account_id)
        return {
            "account_id": account_id,
            "fetched": len(works),
            "new": new_count,
            "seeded": seeded,
        }

    def _maybe_auto_download(self, items: list[dict[str, Any]], account_id: int) -> None:
        settings = load_settings()
        if not settings.get("auto_download_enabled") or not items:
            return
        handler = self._auto_download_handler
        if handler is None:
            return
        rules=self.db.get_cache(f"feed.rules.{account_id}") or {}
        selected=self.matches(items,settings,rules)
        if not selected:
            return

        def run() -> None:
            try:
                if self._current_account()[0]==account_id:
                    handler(selected)
            except Exception:
                logger.exception("Automatic download handler failed")

        threading.Thread(target=run,name="pixiv-auto-download",daemon=True).start()

    @staticmethod
    def matches(items,settings,rules):
        scope = str(settings.get("auto_download_scope") or "all")
        authors = {
            int(value)
            for value in (settings.get("auto_download_authors") or [])
            if str(value).strip().isdigit()
        }
        r18_filter = str(settings.get("auto_download_r18") or "all")
        skip_ai = bool(settings.get("auto_download_skip_ai"))
        include_ugoira = bool(settings.get("auto_download_include_ugoira"))
        selected: list[dict[str, Any]] = []
        for item in items:
            try:
                author_id = int(item.get("author_id") or 0)
                x_restrict = int(item.get("x_restrict") or 0)
                ai_type = int(item.get("ai_type") or 0)
                illust_type = int(item.get("illust_type") or 0)
            except (TypeError, ValueError):
                continue
            if scope == "selected" and author_id not in authors:
                continue
            if r18_filter == "r18" and x_restrict <= 0:
                continue
            if r18_filter == "safe" and x_restrict > 0:
                continue
            rule=rules.get(str(author_id),{})
            if not rule.get("enabled",True):
                continue
            ignored={s.casefold() for s in rule.get("ignore",[])}
            if any(str(tag).strip().casefold() in ignored for tag in item.get("tags",[])):
                continue
            if rule.get("skip_ai",skip_ai) and ai_type == 2:
                continue
            if illust_type > 2:
                continue
            if illust_type == 2 and not rule.get("ugoira",include_ugoira):
                continue
            selected.append(item)
        return selected

    def author_rule(self,account_id,author_id,action,rule):
        with self._lock:
            if self._current_account()[0]!=account_id:
                raise NotAuthenticatedError("账号已变化，请刷新")
            key=f"feed.rules.{account_id}"
            rules=self.db.get_cache(key) or {}
            settings=load_settings()
            author=str(author_id)
            if action=="delete":
                rules.pop(author,None)
            elif action in ("preview","save"):
                rules[author]=rule
            if action in ("save","delete"):
                self.db.set_cache(key,rules)
            sample=[i for i in self.db.list_feed_items(account_id) if i["author_id"]==author_id]
            hits=self.matches(sample,settings,rules)
            return {"rule":rules.get(author),"matches":[i["work_id"] for i in hits],
                    "sample":len(sample),"enabled":bool(settings.get("auto_download_enabled"))}

    def _notify(self, message: str) -> None:
        try:
            from . import runtime

            desktop = getattr(runtime, "desktop", None)
            if desktop is not None:
                desktop.notify("Pixiv Studio · 关注动态", message)
        except Exception:  # noqa: BLE001
            logger.exception("Unable to send feed notification")

    def get_feed(self, *, refresh: bool = False) -> dict[str, Any]:
        account_id, _ = self._current_account()
        if refresh:
            self.sync(seed_if_empty=True, notify=False)
        elif self.db.feed_item_count(account_id) == 0:
            self.sync(seed_if_empty=True, notify=False)
        if self._current_account()[0]!=account_id:
            raise NotAuthenticatedError("账号已切换，请重新刷新")
        ignored=set(self.db.get_cache(f"feed.ignored.{account_id}") or [])
        items = self.db.list_feed_items(account_id)
        library = self.db.library_map()
        active = self.db.active_job_map()
        for item in items:
            work_id = int(item.get("work_id") or 0)
            item["ignored"]=work_id in ignored
            saved = library.get(work_id)
            running = active.get(work_id)
            item["is_downloaded"] = bool(saved)
            item["library_folder"] = str(saved.get("folder") or "") if saved else None
            item["active_job_id"] = str(running.get("id")) if running else None
            item["active_job_status"] = str(running.get("status")) if running else None
            date_utc = str(item.get("date_utc") or "")
            item["index"] = 0
            item["date_local"] = local_date(date_utc) if date_utc else ""
            item["datetime_local"] = local_datetime_text(date_utc) if date_utc else ""
        return {
            "account_id": account_id,
            "items": items,
            "unread": self.db.feed_unread_count(account_id),
            "fetched_at": self.db.get_cache(f"feed.synced.{account_id}") or "",
            "next_check": datetime.fromtimestamp(max(time.time(),self._last_sync_attempt+
                max(1,int(load_settings().get("feed_refresh_minutes") or 60))*60),timezone.utc).isoformat(),
        }

    def change_state(self, account: int, work_id: int, state: str):
        with self._lock:
            if self._current_account()[0]!=account:
                raise NotAuthenticatedError("账号已切换，请重新刷新")
            key=f"feed.ignored.{account}"
            ignored=set(self.db.get_cache(key) or [])
            if state=="ignore":
                ignored.add(work_id)
            else:
                ignored.discard(work_id)
            self.db.set_feed_state(account,work_id,state)
            self.db.set_cache(key,sorted(ignored))
            return self.unread_count()

    def unread_count(self) -> dict[str, Any]:
        account_id, _ = self._current_account(allow_missing=True)
        if not account_id:
            return {"account_id": 0, "unread": 0}
        return {"account_id": account_id, "unread": self.db.feed_unread_count(account_id)}

    def mark_read(self, work_ids: list[int] | None = None) -> dict[str, Any]:
        account_id, _ = self._current_account()
        changed = self.db.mark_feed_read(account_id, work_ids)
        return {"marked": changed, "unread": self.db.feed_unread_count(account_id)}
