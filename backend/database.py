from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any, Iterable

from .timeutil import now_iso


def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


SCHEMA_VERSION = 1


def snapshot(source: sqlite3.Connection, path: Path, version: int) -> Path:
    # SQLite's backup API includes committed WAL pages. Never copy the data directory.
    folder = path.parent / "migration-backups"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{path.stem}-v{version}-to-v{SCHEMA_VERSION}-{uuid.uuid4().hex[:12]}.db"
    partial = dest.with_suffix(".partial")
    with closing(sqlite3.connect(partial)) as copy:
        source.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("索引快照校验失败，未执行迁移")
        if copy.execute("PRAGMA user_version").fetchone()[0] != version:
            raise RuntimeError("索引版本已变化，请重新启动")
        copy.execute("PRAGMA journal_mode=DELETE")
    partial.replace(dest)
    return dest


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        try:
            version = self._conn.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("此图库由更新版本创建，请使用新版程序打开")
            existing = self._conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' LIMIT 1").fetchone()
            if existing and version < SCHEMA_VERSION:
                snapshot(self._conn, path, version)
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._init_schema()
        except BaseException:
            self._conn.close()
            raise

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS authors (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    avatar_url TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    auth_level INTEGER NOT NULL DEFAULT 0,
                    works_count INTEGER NOT NULL DEFAULT 0,
                    r18_count INTEGER NOT NULL DEFAULT 0,
                    total_pages INTEGER NOT NULL DEFAULT 0,
                    fetched_at TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS works (
                    id INTEGER PRIMARY KEY,
                    author_id INTEGER NOT NULL,
                    author_name TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    date_utc TEXT NOT NULL DEFAULT '',
                    page_count INTEGER NOT NULL DEFAULT 0,
                    x_restrict INTEGER NOT NULL DEFAULT 0,
                    illust_type INTEGER NOT NULL DEFAULT 0,
                    ai_type INTEGER NOT NULL DEFAULT 0,
                    thumb_url TEXT NOT NULL DEFAULT '',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    is_masked INTEGER NOT NULL DEFAULT 0,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_works_author ON works(author_id);

                CREATE TABLE IF NOT EXISTS cache (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    work_id INTEGER NOT NULL,
                    author_id INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL DEFAULT '',
                    folder TEXT NOT NULL DEFAULT '',
                    kind TEXT NOT NULL DEFAULT 'illust',
                    status TEXT NOT NULL DEFAULT 'queued',
                    total_pages INTEGER NOT NULL DEFAULT 0,
                    done_pages INTEGER NOT NULL DEFAULT 0,
                    failed_pages INTEGER NOT NULL DEFAULT 0,
                    total_bytes INTEGER NOT NULL DEFAULT 0,
                    error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT '',
                    started_at TEXT,
                    finished_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);

                CREATE TABLE IF NOT EXISTS library (
                    work_id INTEGER PRIMARY KEY,
                    kind TEXT NOT NULL DEFAULT 'illust',
                    author_id INTEGER NOT NULL DEFAULT 0,
                    author_name TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    date_utc TEXT NOT NULL DEFAULT '',
                    folder TEXT NOT NULL DEFAULT '',
                    page_count INTEGER NOT NULL DEFAULT 0,
                    bytes INTEGER NOT NULL DEFAULT 0,
                    thumb_url TEXT NOT NULL DEFAULT '',
                    x_restrict INTEGER NOT NULL DEFAULT 0,
                    animation_path TEXT NOT NULL DEFAULT '',
                    archive_path TEXT NOT NULL DEFAULT '',
                    frame_count INTEGER NOT NULL DEFAULT 0,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    completed_at TEXT NOT NULL DEFAULT ''
                );
                CREATE INDEX IF NOT EXISTS idx_library_completed ON library(completed_at);

                CREATE TABLE IF NOT EXISTS feed_items (
                    account_id INTEGER NOT NULL,
                    work_id INTEGER NOT NULL,
                    author_id INTEGER NOT NULL DEFAULT 0,
                    author_name TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL DEFAULT '',
                    date_utc TEXT NOT NULL DEFAULT '',
                    page_count INTEGER NOT NULL DEFAULT 0,
                    x_restrict INTEGER NOT NULL DEFAULT 0,
                    illust_type INTEGER NOT NULL DEFAULT 0,
                    ai_type INTEGER NOT NULL DEFAULT 0,
                    thumb_url TEXT NOT NULL DEFAULT '',
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    first_seen_at TEXT NOT NULL DEFAULT '',
                    read_at TEXT,
                    PRIMARY KEY (account_id, work_id)
                );
                CREATE INDEX IF NOT EXISTS idx_feed_unread
                    ON feed_items(account_id, read_at);

                CREATE TABLE IF NOT EXISTS wallpaper_index (
                    root TEXT NOT NULL,
                    path TEXT NOT NULL,
                    folder TEXT NOT NULL DEFAULT '',
                    file_name TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'download_root',
                    work_id INTEGER NOT NULL DEFAULT 0,
                    title TEXT NOT NULL DEFAULT '',
                    author_id INTEGER NOT NULL DEFAULT 0,
                    author_name TEXT NOT NULL DEFAULT '',
                    author_key TEXT NOT NULL DEFAULT '',
                    date_local TEXT NOT NULL DEFAULT '',
                    x_restrict INTEGER NOT NULL DEFAULT 0,
                    width INTEGER NOT NULL DEFAULT 0,
                    height INTEGER NOT NULL DEFAULT 0,
                    bytes INTEGER NOT NULL DEFAULT 0,
                    mtime_ns INTEGER NOT NULL DEFAULT 0,
                    favorite INTEGER NOT NULL DEFAULT 0,
                    seen INTEGER NOT NULL DEFAULT 0,
                    hidden INTEGER NOT NULL DEFAULT 0,
                    tags_json TEXT NOT NULL DEFAULT '[]',
                    note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (root, path)
                );
                CREATE INDEX IF NOT EXISTS idx_wallpaper_root_folder
                    ON wallpaper_index(root, folder);

                CREATE TABLE IF NOT EXISTS saved_views (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    filters_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT ''
                );
                """
            )
            columns = {
                row["name"] for row in self._conn.execute("PRAGMA table_info(jobs)")
            }
            if "queue_order" not in columns:
                self._conn.execute(
                    "ALTER TABLE jobs ADD COLUMN queue_order INTEGER NOT NULL DEFAULT 0"
                )
            if "kind" not in columns:
                self._conn.execute(
                    "ALTER TABLE jobs ADD COLUMN kind TEXT NOT NULL DEFAULT 'illust'"
                )
            self._conn.execute(
                "UPDATE jobs SET queue_order = rowid WHERE queue_order = 0"
            )
            library_columns = {
                row["name"] for row in self._conn.execute("PRAGMA table_info(library)")
            }
            for name, definition in (
                ("kind", "TEXT NOT NULL DEFAULT 'illust'"),
                ("animation_path", "TEXT NOT NULL DEFAULT ''"),
                ("archive_path", "TEXT NOT NULL DEFAULT ''"),
                ("frame_count", "INTEGER NOT NULL DEFAULT 0"),
                ("duration_ms", "INTEGER NOT NULL DEFAULT 0"),
                ("width", "INTEGER NOT NULL DEFAULT 0"),
                ("height", "INTEGER NOT NULL DEFAULT 0"),
            ):
                if name not in library_columns:
                    self._conn.execute(
                        f"ALTER TABLE library ADD COLUMN {name} {definition}"
                    )
            wallpaper_columns = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(wallpaper_index)")
            }
            for name, definition in (
                ("favorite", "INTEGER NOT NULL DEFAULT 0"),
                ("seen", "INTEGER NOT NULL DEFAULT 0"),
                ("hidden", "INTEGER NOT NULL DEFAULT 0"),
                ("tags_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("note", "TEXT NOT NULL DEFAULT ''"),
            ):
                if name not in wallpaper_columns:
                    self._conn.execute(
                        f"ALTER TABLE wallpaper_index ADD COLUMN {name} {definition}"
                    )

            self._finish_migration()

    def _finish_migration(self) -> None:
        if self._conn.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            self._conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    # ------------------------------------------------------------------ authors

    def get_author(self, author_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM authors WHERE id = ?", (author_id,)
            ).fetchone()
        return _row(row)

    def save_author_cache(
        self,
        author_id: int,
        profile: dict[str, Any],
        works: list[dict[str, Any]],
        auth_level: int,
    ) -> None:
        r18_count = sum(1 for work in works if int(work.get("x_restrict") or 0) > 0)
        total_pages = sum(int(work.get("page_count") or 0) for work in works)
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO authors (
                    id, name, avatar_url, description, auth_level,
                    works_count, r18_count, total_pages, fetched_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    avatar_url = excluded.avatar_url,
                    description = excluded.description,
                    auth_level = excluded.auth_level,
                    works_count = excluded.works_count,
                    r18_count = excluded.r18_count,
                    total_pages = excluded.total_pages,
                    fetched_at = excluded.fetched_at
                """,
                (
                    author_id,
                    str(profile.get("name") or ""),
                    str(profile.get("avatar_url") or ""),
                    str(profile.get("description") or ""),
                    int(auth_level),
                    len(works),
                    r18_count,
                    total_pages,
                    now_iso(),
                ),
            )
            ids = []
            for work in works:
                work_id = int(work["id"])
                ids.append(work_id)
                self._conn.execute(
                    """
                    INSERT INTO works (
                        id, author_id, author_name, title, date_utc, page_count,
                        x_restrict, illust_type, ai_type, thumb_url, tags_json,
                        is_masked, width, height
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        author_id = excluded.author_id,
                        author_name = excluded.author_name,
                        title = excluded.title,
                        date_utc = excluded.date_utc,
                        page_count = excluded.page_count,
                        x_restrict = excluded.x_restrict,
                        illust_type = excluded.illust_type,
                        ai_type = excluded.ai_type,
                        thumb_url = excluded.thumb_url,
                        tags_json = excluded.tags_json,
                        is_masked = excluded.is_masked,
                        width = excluded.width,
                        height = excluded.height
                    """,
                    (
                        work_id,
                        author_id,
                        str(work.get("author_name") or profile.get("name") or ""),
                        str(work.get("title") or ""),
                        str(work.get("date_utc") or ""),
                        int(work.get("page_count") or 0),
                        int(work.get("x_restrict") or 0),
                        int(work.get("illust_type") or 0),
                        int(work.get("ai_type") or 0),
                        str(work.get("thumb_url") or ""),
                        json.dumps(work.get("tags") or [], ensure_ascii=False),
                        1 if work.get("is_masked") else 0,
                        int(work.get("width") or 0),
                        int(work.get("height") or 0),
                    ),
                )
            if ids:
                placeholders = ",".join("?" for _ in ids)
                self._conn.execute(
                    f"DELETE FROM works WHERE author_id = ? AND id NOT IN ({placeholders})",
                    (author_id, *ids),
                )
            else:
                self._conn.execute("DELETE FROM works WHERE author_id = ?", (author_id,))

    def get_works_by_author(self, author_id: int) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM works WHERE author_id = ? ORDER BY date_utc DESC, id DESC",
                (author_id,),
            ).fetchall()
        works = []
        for row in rows:
            work = dict(row)
            try:
                work["tags"] = json.loads(work.pop("tags_json") or "[]")
            except Exception:
                work["tags"] = []
            work["is_masked"] = bool(work.get("is_masked"))
            works.append(work)
        return works

    def ai_labels(self) -> dict[int,int]:
        with self._lock:
            return dict(self._conn.execute("SELECT id,ai_type FROM works WHERE ai_type IN (1,2)"))

    def get_work(self, work_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM works WHERE id = ?", (work_id,)
            ).fetchone()
        if row is None:
            return None
        work = dict(row)
        try:
            work["tags"] = json.loads(work.pop("tags_json") or "[]")
        except Exception:
            work["tags"] = []
        work["is_masked"] = bool(work.get("is_masked"))
        return work

    def search_authors(self, query: str, limit: int = 6) -> list[dict[str, Any]]:
        text = str(query or "").strip()
        if not text:
            return []
        pattern = f"%{text}%"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM authors
                WHERE CAST(id AS TEXT) = ? OR name LIKE ?
                ORDER BY works_count DESC, name ASC
                LIMIT ?
                """,
                (text, pattern, max(1, min(50, int(limit)))),
            ).fetchall()
        return [dict(row) for row in rows]

    def search_works(self, query: str, limit: int = 6) -> list[dict[str, Any]]:
        text = str(query or "").strip()
        if not text:
            return []
        pattern = f"%{text}%"
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM works
                WHERE CAST(id AS TEXT) LIKE ?
                   OR title LIKE ?
                   OR author_name LIKE ?
                   OR tags_json LIKE ?
                ORDER BY date_utc DESC, id DESC
                LIMIT ?
                """,
                (pattern, pattern, pattern, pattern, max(1, min(50, int(limit)))),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["tags"] = json.loads(item.pop("tags_json") or "[]")
            except Exception:
                item["tags"] = []
            item["is_masked"] = bool(item.get("is_masked"))
            result.append(item)
        return result

    def upsert_work(self, work: dict[str, Any]) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO works (
                    id, author_id, author_name, title, date_utc, page_count,
                    x_restrict, illust_type, ai_type, thumb_url, tags_json,
                    is_masked, width, height
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    author_id = excluded.author_id,
                    author_name = excluded.author_name,
                    title = excluded.title,
                    date_utc = excluded.date_utc,
                    page_count = excluded.page_count,
                    x_restrict = excluded.x_restrict,
                    illust_type = excluded.illust_type,
                    ai_type = excluded.ai_type,
                    thumb_url = excluded.thumb_url,
                    tags_json = excluded.tags_json,
                    is_masked = excluded.is_masked,
                    width = excluded.width,
                    height = excluded.height
                """,
                (
                    int(work["id"]),
                    int(work.get("author_id") or 0),
                    str(work.get("author_name") or ""),
                    str(work.get("title") or ""),
                    str(work.get("date_utc") or ""),
                    int(work.get("page_count") or 0),
                    int(work.get("x_restrict") or 0),
                    int(work.get("illust_type") or 0),
                    int(work.get("ai_type") or 0),
                    str(work.get("thumb_url") or ""),
                    json.dumps(work.get("tags") or [], ensure_ascii=False),
                    1 if work.get("is_masked") else 0,
                    int(work.get("width") or 0),
                    int(work.get("height") or 0),
                ),
            )

    # -------------------------------------------------------------------- cache

    def get_cache(self, key: str) -> Any | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM cache WHERE key = ?", (key,)
            ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row["value"])
        except Exception:
            return None

    def set_cache(self, key: str, value: Any) -> None:
        with self._lock, self._conn:
            self._set_cache(key, value)

    def _set_cache(self, key: str, value: Any) -> None:
        self._conn.execute(
            """
            INSERT INTO cache (key, value, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, json.dumps(value, ensure_ascii=False), now_iso()),
        )

    def clear_cache_prefix(self, prefix: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM cache WHERE key LIKE ?", (prefix + "%",))

    # --------------------------------------------------------------------- jobs

    _JOB_FIELDS = {
        "kind",
        "status",
        "folder",
        "total_pages",
        "done_pages",
        "failed_pages",
        "total_bytes",
        "error",
        "started_at",
        "finished_at",
        "title",
        "queue_order",
    }

    def create_job(self, job: dict[str, Any]) -> None:
        with self._lock, self._conn:
            queue_order = int(job.get("queue_order") or 0)
            if queue_order <= 0:
                row = self._conn.execute(
                    "SELECT COALESCE(MAX(queue_order), 0) + 1 AS next_order FROM jobs"
                ).fetchone()
                queue_order = int(row["next_order"])
            job["queue_order"] = queue_order
            self._conn.execute(
                """
                INSERT INTO jobs (
                    id, work_id, author_id, title, folder, kind, status, total_pages,
                    done_pages, failed_pages, total_bytes, error, created_at,
                    started_at, finished_at, queue_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job["id"],
                    int(job["work_id"]),
                    int(job.get("author_id") or 0),
                    str(job.get("title") or ""),
                    str(job.get("folder") or ""),
                    str(job.get("kind") or "illust"),
                    job.get("status") or "queued",
                    int(job.get("total_pages") or 0),
                    int(job.get("done_pages") or 0),
                    int(job.get("failed_pages") or 0),
                    int(job.get("total_bytes") or 0),
                    str(job.get("error") or ""),
                    job.get("created_at") or now_iso(),
                    job.get("started_at"),
                    job.get("finished_at"),
                    queue_order,
                ),
            )

    def update_job(self, job_id: str, **fields: Any) -> None:
        if not fields:
            return
        unknown = set(fields) - self._JOB_FIELDS
        if unknown:
            raise ValueError("unknown job fields: " + ", ".join(sorted(unknown)))
        assignments = ", ".join(f"{key} = ?" for key in fields)
        with self._lock, self._conn:
            self._conn.execute(
                f"UPDATE jobs SET {assignments} WHERE id = ?",
                (*fields.values(), job_id),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
        return _row(row)

    def list_jobs(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM jobs WHERE status IN ('running','paused','queued') OR id IN                 (SELECT id FROM jobs WHERE status NOT IN ('running','paused','queued') ORDER BY created_at DESC LIMIT ?)                 ORDER BY created_at DESC",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def find_active_job(self, work_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM jobs
                WHERE work_id = ? AND status IN ('queued', 'running', 'paused')
                ORDER BY created_at ASC LIMIT 1
                """,
                (work_id,),
            ).fetchone()
        return _row(row)

    def active_job_map(self) -> dict[int, dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('queued', 'running', 'paused')
                ORDER BY created_at ASC
                """
            ).fetchall()
        result: dict[int, dict[str, Any]] = {}
        for row in rows:
            item = dict(row)
            result.setdefault(int(item["work_id"]), item)
        return result

    def next_queued_job(self) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM jobs WHERE status = 'queued'
                ORDER BY queue_order ASC, created_at ASC LIMIT 1
                """
            ).fetchone()
        return _row(row)

    def claim_next_queued_job(self) -> dict[str, Any] | None:
        with self._lock, self._conn:
            row = self._conn.execute(
                """
                SELECT * FROM jobs WHERE status = 'queued'
                ORDER BY queue_order ASC, created_at ASC LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            job = dict(row)
            self._conn.execute(
                """
                UPDATE jobs
                SET status = 'running', started_at = ?, finished_at = NULL,
                    error = '', done_pages = 0, failed_pages = 0,
                    total_bytes = 0
                WHERE id = ? AND status = 'queued'
                """,
                (now_iso(), job["id"]),
            )
            job["status"] = "running"
            job["started_at"] = now_iso()
            job["finished_at"] = None
            job["error"] = ""
            job["done_pages"] = 0
            job["failed_pages"] = 0
            job["total_bytes"] = 0
            return job

    def requeue_interrupted_jobs(self) -> int:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                """
                UPDATE jobs
                SET status = 'queued', error = '', done_pages = 0,
                    failed_pages = 0, total_bytes = 0, finished_at = NULL
                WHERE status = 'running'
                """
            )
            return cursor.rowcount

    def delete_job(self, job_id: str) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

    def next_queue_order(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(queue_order), 0) + 1 AS next_order FROM jobs"
            ).fetchone()
        return int(row["next_order"])

    def list_queued_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM jobs WHERE status = 'queued' "
                "ORDER BY queue_order ASC, created_at ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def move_queued_job(self, job_id: str, direction: str) -> bool:
        if direction not in ("up", "down"):
            return False
        with self._lock, self._conn:
            rows = self._conn.execute(
                "SELECT id FROM jobs WHERE status = 'queued' "
                "ORDER BY queue_order ASC, created_at ASC"
            ).fetchall()
            ids = [str(row["id"]) for row in rows]
            if job_id not in ids:
                return False
            index = ids.index(job_id)
            target = index - 1 if direction == "up" else index + 1
            if target < 0 or target >= len(ids):
                return False
            ids[index], ids[target] = ids[target], ids[index]
            for order, item_id in enumerate(ids, 1):
                self._conn.execute(
                    "UPDATE jobs SET queue_order = ? WHERE id = ?",
                    (order, item_id),
                )
        return True

    def active_job_count(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS count FROM jobs "
                "WHERE status IN ('queued', 'running', 'paused')"
            ).fetchone()
        return int(row["count"])

    # ------------------------------------------------------------------ library

    def upsert_library(self, item: dict[str, Any]) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO library (
                    work_id, kind, author_id, author_name, title, date_utc, folder,
                    page_count, bytes, thumb_url, x_restrict, animation_path,
                    archive_path, frame_count, duration_ms, width, height,
                    completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(work_id) DO UPDATE SET
                    kind = excluded.kind,
                    author_id = excluded.author_id,
                    author_name = excluded.author_name,
                    title = excluded.title,
                    date_utc = excluded.date_utc,
                    folder = excluded.folder,
                    page_count = excluded.page_count,
                    bytes = excluded.bytes,
                    thumb_url = excluded.thumb_url,
                    x_restrict = excluded.x_restrict,
                    animation_path = excluded.animation_path,
                    archive_path = excluded.archive_path,
                    frame_count = excluded.frame_count,
                    duration_ms = excluded.duration_ms,
                    width = excluded.width,
                    height = excluded.height,
                    completed_at = excluded.completed_at
                """,
                (
                    int(item["work_id"]),
                    str(item.get("kind") or "illust"),
                    int(item.get("author_id") or 0),
                    str(item.get("author_name") or ""),
                    str(item.get("title") or ""),
                    str(item.get("date_utc") or ""),
                    str(item.get("folder") or ""),
                    int(item.get("page_count") or 0),
                    int(item.get("bytes") or 0),
                    str(item.get("thumb_url") or ""),
                    int(item.get("x_restrict") or 0),
                    str(item.get("animation_path") or ""),
                    str(item.get("archive_path") or ""),
                    int(item.get("frame_count") or 0),
                    int(item.get("duration_ms") or 0),
                    int(item.get("width") or 0),
                    int(item.get("height") or 0),
                    item.get("completed_at") or now_iso(),
                ),
            )

    def get_library_item(self, work_id: int) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM library WHERE work_id = ?", (work_id,)
            ).fetchone()
        return _row(row)

    def list_library(self, kind: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            if kind:
                rows = self._conn.execute(
                    "SELECT * FROM library WHERE kind = ? ORDER BY completed_at DESC",
                    (kind,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM library ORDER BY completed_at DESC"
                ).fetchall()
        return [dict(row) for row in rows]

    def library_work_ids(self) -> set[int]:
        with self._lock:
            rows = self._conn.execute("SELECT work_id FROM library").fetchall()
        return {int(row["work_id"]) for row in rows}

    def library_map(self) -> dict[int, dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM library").fetchall()
        return {int(row["work_id"]): dict(row) for row in rows}

    def remove_library_item(self, work_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM library WHERE work_id = ?", (work_id,))

    def recent_work_ids(self, days: int) -> set[int]:
        with self._lock:
            return {r[0] for r in self._conn.execute(
                "SELECT work_id FROM library WHERE julianday('now')-julianday(completed_at) BETWEEN 0 AND ?",(days,))}

    def dashboard(self, root: str, viewed: str = '') -> dict[str, Any]:
        """Read only the existing index. Never call the gallery scan on startup."""
        with self._lock:
            data = dict(self._conn.execute("""
                SELECT COUNT(DISTINCT CASE WHEN work_id > 0 THEN work_id END) AS works,
                       COUNT(*) AS images, COUNT(CASE WHEN bytes > 0 THEN 1 END) AS measured,
                       COALESCE(SUM(MAX(bytes,0)),0) AS bytes
                FROM wallpaper_index WHERE root = ?
            """, (root,)).fetchone())
            data["recent"] = [r[0] for r in self._conn.execute(
                "SELECT title FROM library WHERE x_restrict=0 ORDER BY completed_at DESC LIMIT 2"
            )]
            row = self._conn.execute(
                "SELECT file_name FROM wallpaper_index WHERE root=? AND path=? AND hidden=0 AND x_restrict=0",
                (root, viewed),
            ).fetchone() if viewed else None
            data["viewed"] = row[0] if row else ""
            data["failed"] = self._conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status='failed'"
            ).fetchone()[0]
            data["active"] = self._conn.execute(
                "SELECT COUNT(*) FROM jobs WHERE status IN ('running','queued','paused')"
            ).fetchone()[0]
        return data

    def library_summary(self, kind: str | None = None) -> dict[str, Any]:
        with self._lock:
            if kind:
                row = self._conn.execute(
                    "SELECT COUNT(*) AS items, COALESCE(SUM(bytes), 0) AS bytes, "
                    "COALESCE(SUM(page_count), 0) AS pages FROM library WHERE kind = ?",
                    (kind,),
                ).fetchone()
            else:
                row = self._conn.execute(
                    "SELECT COUNT(*) AS items, COALESCE(SUM(bytes), 0) AS bytes, "
                    "COALESCE(SUM(page_count), 0) AS pages FROM library"
                ).fetchone()
        return dict(row)

    # ------------------------------------------------------------ wallpaper index

    _WALLPAPER_INDEX_FIELDS = (
        "root",
        "path",
        "folder",
        "file_name",
        "source",
        "work_id",
        "title",
        "author_id",
        "author_name",
        "author_key",
        "date_local",
        "x_restrict",
        "width",
        "height",
        "bytes",
        "mtime_ns",
    )

    def load_wallpaper_items(self, root: str, decorate):
        # Stream the cursor straight into the live index, without also retaining
        # a full result set of sqlite3.Row and a second list of dictionaries.
        fields = self._WALLPAPER_INDEX_FIELDS[1:] + ("favorite","seen","hidden","tags_json","note")
        with self._lock, closing(self._conn.cursor()) as cursor:
            cursor.row_factory = None
            cursor.execute(f"SELECT {','.join(fields)} FROM wallpaper_index WHERE root = ?", (root,))
            return [decorate(dict(zip(fields, row))) for row in cursor]

    def wallpaper_index_rows(self, root: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM wallpaper_index WHERE root = ?", (root,)
            ).fetchall()
        return [dict(row) for row in rows]

    def upsert_wallpaper_index(self, rows: list[dict[str, Any]]) -> None:
        with self._lock, self._conn:
            self._upsert_wallpaper_index(rows)

    def _upsert_wallpaper_index(self, rows: Iterable[dict[str, Any]]) -> None:
        if not rows:
            return
        updated_at = now_iso()
        fields = self._WALLPAPER_INDEX_FIELDS
        values = (
            (
                str(row.get("root") or ""),
                str(row.get("path") or ""),
                str(row.get("folder") or ""),
                str(row.get("file_name") or ""),
                str(row.get("source") or "download_root"),
                int(row.get("work_id") or 0),
                str(row.get("title") or ""),
                int(row.get("author_id") or 0),
                str(row.get("author_name") or ""),
                str(row.get("author_key") or "unknown"),
                str(row.get("date_local") or ""),
                int(row.get("x_restrict") or 0),
                int(row.get("width") or 0),
                int(row.get("height") or 0),
                int(row.get("bytes") or 0),
                int(row.get("mtime_ns") or 0),
                updated_at,
            )
            for row in rows
        )
        assignments = ", ".join(
            f"{name} = excluded.{name}" for name in fields if name not in ("root", "path")
        ) + ", updated_at = excluded.updated_at"
        placeholders = ",".join("?" for _ in range(len(fields) + 1))
        self._conn.executemany(
            f"""
            INSERT INTO wallpaper_index ({", ".join(fields)}, updated_at)
            VALUES ({placeholders})
            ON CONFLICT(root, path) DO UPDATE SET {assignments}
            """,
            values,
        )

    def delete_wallpaper_index(self, root: str, paths: list[str]) -> None:
        with self._lock, self._conn:
            self._delete_wallpaper_index(root, paths)

    def _delete_wallpaper_index(self, root: str, paths: list[str]) -> None:
        if not paths:
            return
        for start in range(0, len(paths), 500):
            chunk = paths[start : start + 500]
            placeholders = ",".join("?" for _ in chunk)
            self._conn.execute(
                f"DELETE FROM wallpaper_index "
                f"WHERE root = ? AND path IN ({placeholders})",
                (root, *chunk),
            )

    def commit_wallpaper_scan(self, root, rows, deletes, cache_key, snapshot):
        with self._lock, self._conn:
            self._upsert_wallpaper_index(rows)
            self._delete_wallpaper_index(root, deletes)
            self._set_cache(cache_key, snapshot)

    def apply_gallery_changes(self, root: str, changes: dict[str, dict]) -> None:
        # All selected rows succeed or the entire transaction is rolled back.
        with self._lock, self._conn:
            for path, fields in changes.items():
                values = {k: int(v) for k, v in fields.items() if k in ("favorite", "seen", "hidden")}
                if "tags" in fields:
                    values["tags_json"] = json.dumps(fields["tags"], ensure_ascii=False)
                assignments = ", ".join(f"{k}=?" for k in values)
                cursor = self._conn.execute(
                    f"UPDATE wallpaper_index SET {assignments},updated_at=? WHERE root=? AND path=?",
                    [*values.values(), now_iso(), root, path])
                if cursor.rowcount != 1:
                    raise ValueError("Gallery index changed")

    def update_wallpaper_fields(
        self,
        root: str,
        paths: list[str],
        fields: dict[str, Any],
    ) -> int:
        if not paths or not fields:
            return 0
        allowed = {"favorite", "seen", "hidden", "tags_json", "note"}
        cleaned = {key: value for key, value in fields.items() if key in allowed}
        if not cleaned:
            return 0
        assignments = ", ".join(f"{key} = ?" for key in cleaned)
        parameters = [*cleaned.values(), now_iso(), root]
        updated = 0
        with self._lock, self._conn:
            for start in range(0, len(paths), 500):
                chunk = paths[start : start + 500]
                placeholders = ",".join("?" for _ in chunk)
                cursor = self._conn.execute(
                    f"UPDATE wallpaper_index SET {assignments}, updated_at = ? "
                    f"WHERE root = ? AND path IN ({placeholders})",
                    (*parameters, *chunk),
                )
                updated += int(cursor.rowcount or 0)
        return updated

    # ------------------------------------------------------------------ views

    def list_saved_views(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM saved_views ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def create_saved_view(self, name: str, filters_json: str) -> dict[str, Any]:
        now = now_iso()
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "INSERT INTO saved_views (name, filters_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (name, filters_json, now, now),
            )
            view_id = int(cursor.lastrowid)
        return {
            "id": view_id,
            "name": name,
            "filters_json": filters_json,
            "created_at": now,
            "updated_at": now,
        }

    def delete_saved_view(self, view_id: int) -> bool:
        with self._lock, self._conn:
            cursor = self._conn.execute(
                "DELETE FROM saved_views WHERE id = ?", (view_id,)
            )
            return bool(cursor.rowcount)

    # ------------------------------------------------------------------- feed

    def feed_item_count(self, account_id: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS count FROM feed_items WHERE account_id = ?",
                (account_id,),
            ).fetchone()
        return int(row["count"])

    def upsert_feed_items(
        self, account_id: int, items: list[dict[str, Any]], seed_read: bool = False
    ) -> tuple[int, list[dict[str, Any]]]:
        new_count = 0
        new_items: list[dict[str, Any]] = []
        now = now_iso()
        with self._lock, self._conn:
            existing = {
                int(row["work_id"])
                for row in self._conn.execute(
                    "SELECT work_id FROM feed_items WHERE account_id = ?",
                    (account_id,),
                )
            }
            for item in items:
                try:
                    work_id = int(item["id"])
                except (KeyError, TypeError, ValueError):
                    continue
                is_new = work_id not in existing
                if is_new:
                    new_count += 1
                    new_items.append(dict(item))
                    existing.add(work_id)
                self._conn.execute(
                    """
                    INSERT INTO feed_items (
                        account_id, work_id, author_id, author_name, title,
                        date_utc, page_count, x_restrict, illust_type, ai_type,
                        thumb_url, tags_json, first_seen_at, read_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(account_id, work_id) DO UPDATE SET
                        author_id = excluded.author_id,
                        author_name = excluded.author_name,
                        title = excluded.title,
                        date_utc = excluded.date_utc,
                        page_count = excluded.page_count,
                        x_restrict = excluded.x_restrict,
                        illust_type = excluded.illust_type,
                        ai_type = excluded.ai_type,
                        thumb_url = excluded.thumb_url,
                        tags_json = excluded.tags_json
                    """,
                    (
                        account_id,
                        work_id,
                        int(item.get("author_id") or 0),
                        str(item.get("author_name") or ""),
                        str(item.get("title") or ""),
                        str(item.get("date_utc") or ""),
                        int(item.get("page_count") or 0),
                        int(item.get("x_restrict") or 0),
                        int(item.get("illust_type") or 0),
                        int(item.get("ai_type") or 0),
                        str(item.get("thumb_url") or ""),
                        json.dumps(item.get("tags") or [], ensure_ascii=False),
                        now,
                        now if (seed_read and is_new) else None,
                    ),
                )
        return new_count, new_items

    def list_feed_items(
        self, account_id: int, limit: int = 500
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM feed_items WHERE account_id = ? "
                "ORDER BY date_utc DESC, work_id DESC LIMIT ?",
                (account_id, limit),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            try:
                item["tags"] = json.loads(item.pop("tags_json") or "[]")
            except Exception:
                item["tags"] = []
            item["is_read"] = bool(item.get("read_at"))
            result.append(item)
        return result

    def feed_unread_count(self, account_id: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS count FROM feed_items "
                "WHERE account_id = ? AND read_at IS NULL",
                (account_id,),
            ).fetchone()
        return int(row["count"])

    def set_feed_state(self, account: int, work_id: int, state: str):
        with self._lock, self._conn:
            self._conn.execute("UPDATE feed_items SET read_at=? WHERE account_id=? AND work_id=?",
                (None if state=="unread" else now_iso(), account,work_id))

    def mark_feed_read(
        self, account_id: int, work_ids: list[int] | None = None
    ) -> int:
        now = now_iso()
        with self._lock, self._conn:
            if work_ids is None:
                cursor = self._conn.execute(
                    "UPDATE feed_items SET read_at = ? "
                    "WHERE account_id = ? AND read_at IS NULL",
                    (now, account_id),
                )
            else:
                if not work_ids:
                    return 0
                placeholders = ",".join("?" for _ in work_ids)
                cursor = self._conn.execute(
                    f"UPDATE feed_items SET read_at = ? "
                    f"WHERE account_id = ? AND read_at IS NULL AND work_id IN ({placeholders})",
                    (now, account_id, *[int(item) for item in work_ids]),
                )
            return cursor.rowcount
