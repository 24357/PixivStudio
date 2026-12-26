from __future__ import annotations

import concurrent.futures
import io
import json
import logging
import os
import random
import threading
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from .auth import AuthService
from .config import APP_VERSION, MAX_PARALLEL_JOBS, load_settings
from .database import Database
from .errors import AppError, PixivError
from .naming import (
    build_work_folder,
    safe_image_filename,
)
from .network import ProxyAwareSession
from .pixiv_client import UA
from .pixiv_service import PixivService
from .timeutil import now_iso

logger = logging.getLogger(__name__)

UGOIRA_DISPLAY_MAX = 1280

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
_thread_local = threading.local()


class DownloadCancelled(Exception):
    pass


class JobControl:
    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._paused = False
        self._cancelled = False
        self._samples = {}
        self._base_pages = None
        self._last_progress = 0.0

    def received(self, size: int) -> None:
        with self._condition:
            sec=int(time.monotonic())
            self._samples[sec]=self._samples.get(sec,0)+size
            if len(self._samples)>8:
                self._samples={s:n for s,n in self._samples.items() if s>=sec-5}

    def metrics(self,done:int,total:int) -> dict:
        with self._condition:
            now=time.monotonic()
            if self._paused or self._cancelled:
                return {}
            # Completed one-second buckets avoid spikes from a partially sampled second.
            speed=sum(self._samples.get(s,0) for s in range(int(now)-5,int(now)))//5
            if self._base_pages is None:
                self._base_pages=(now,done)
                self._last_progress=now
                self._current_pages=done
            if self._current_pages!=done:
                self._current_pages=done
                self._last_progress=now
            started,initial=self._base_pages
            eta=None
            if total>done>initial and now-started>=2 and now-self._last_progress<30:
                eta=max(1,round((total-done)*(now-started)/(done-initial)))
            return {"bytes_per_second":speed, "eta_seconds":eta}

    @property
    def paused(self) -> bool:
        with self._condition:
            return self._paused

    @property
    def cancelled(self) -> bool:
        with self._condition:
            return self._cancelled

    def pause(self) -> None:
        with self._condition:
            self._paused = True
            self._base_pages=None
            self._samples.clear()

    def resume(self) -> None:
        with self._condition:
            self._paused = False
            self._condition.notify_all()

    def cancel(self) -> None:
        with self._condition:
            self._cancelled = True
            self._condition.notify_all()

    def wait_ready(self) -> None:
        with self._condition:
            while self._paused and not self._cancelled:
                self._condition.wait(timeout=0.5)
            if self._cancelled:
                raise DownloadCancelled()


def _image_session() -> requests.Session:
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = ProxyAwareSession()
        session.headers.update(
            {
                "User-Agent": UA,
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }
        )
        _thread_local.session = session
    return session


def _valid_image(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        with Image.open(path) as image:
            image.verify()
        return True
    except Exception:
        return False


def _valid_zip(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        with zipfile.ZipFile(path) as archive:
            return bool(archive.namelist())
    except Exception:
        return False


def _download_ugoira_archive(
    client: Any,
    url: str,
    destination: Path,
    referer: str,
    control: JobControl,
    tries: int = 6,
) -> tuple[bool, int, str]:
    if destination.exists() and _valid_zip(destination):
        return True, 0, ""
    temporary = destination.with_name(destination.name + ".part")
    last_error = ""
    for attempt in range(1, tries + 1):
        control.wait_ready()
        try:
            with client.session.get(
                url,
                headers={"Referer": referer},
                timeout=(15, 300),
                stream=True,
            ) as response:
                if response.status_code != 200:
                    last_error = f"HTTP {response.status_code}"
                    if response.status_code in (403, 429, 500, 502, 503, 504):
                        time.sleep(min(45, 2 ** attempt))
                    else:
                        time.sleep(min(15, 2 ** attempt))
                    continue
                expected = response.headers.get("Content-Length")
                written = 0
                with open(temporary, "wb") as handle:
                    for chunk in response.iter_content(chunk_size=131072):
                        if not chunk:
                            continue
                        control.wait_ready()
                        handle.write(chunk)
                        control.received(len(chunk))
                        written += len(chunk)
                if expected and written != int(expected):
                    last_error = f"大小不一致 {written}/{expected}"
                    temporary.unlink(missing_ok=True)
                    time.sleep(min(20, 2 ** attempt))
                    continue
                if not _valid_zip(temporary):
                    last_error = "动图压缩包格式异常"
                    temporary.unlink(missing_ok=True)
                    time.sleep(min(20, 2 ** attempt))
                    continue
                os.replace(temporary, destination)
                return True, written, ""
        except DownloadCancelled:
            temporary.unlink(missing_ok=True)
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            temporary.unlink(missing_ok=True)
            if attempt < tries:
                time.sleep(min(45, 2 ** attempt) + random.random())
    return False, 0, last_error or "动图压缩包下载失败"


def _build_ugoira_animation(
    archive_path: Path,
    frames_meta: list[dict[str, Any]],
    animation_path: Path,
    control: JobControl,
    on_progress: Any = None,
) -> dict[str, int]:
    frame_count = len(frames_meta)
    limit = (
        UGOIRA_DISPLAY_MAX
        if frame_count <= 80
        else 960
        if frame_count <= 160
        else 720
    )
    images: list[Image.Image] = []
    delays: list[int] = []
    target_width = 0
    target_height = 0
    duration_ms = 0
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        by_basename = {Path(name).name: name for name in names}
        for index, entry in enumerate(frames_meta, 1):
            if not isinstance(entry, dict):
                continue
            control.wait_ready()
            filename = str(entry.get("file") or "")
            member = filename if filename in names else by_basename.get(Path(filename).name)
            if not member:
                raise PixivError(f"动图压缩包缺少第 {index} 帧：{filename}")
            with archive.open(member) as handle:
                data = handle.read()
            with Image.open(io.BytesIO(data)) as raw:
                frame = raw.convert("RGB")
            if not images:
                original_width, original_height = frame.size
                scale = min(1.0, limit / max(1, max(original_width, original_height)))
                target_width = max(1, round(original_width * scale))
                target_height = max(1, round(original_height * scale))
            if frame.size != (target_width, target_height):
                frame = frame.resize(
                    (target_width, target_height), Image.Resampling.LANCZOS
                )
            images.append(frame)
            delay = max(10, int(entry.get("delay") or 50))
            delays.append(delay)
            duration_ms += delay
            if callable(on_progress):
                on_progress(index)
    if not images:
        raise PixivError("动图没有可用帧")
    temporary = animation_path.with_name(animation_path.name + ".part")
    try:
        images[0].save(
            temporary,
            format="WEBP",
            save_all=True,
            append_images=images[1:],
            duration=delays,
            loop=0,
            quality=82,
            method=4,
        )
        os.replace(temporary, animation_path)
    finally:
        temporary.unlink(missing_ok=True)
    return {
        "frame_count": len(images),
        "duration_ms": duration_ms,
        "width": target_width,
        "height": target_height,
    }


def _list_images(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return [
        item
        for item in folder.iterdir()
        if item.is_file() and item.suffix.lower() in IMAGE_SUFFIXES
    ]


def _download_image(
    url: str,
    destination: Path,
    referer: str,
    tries: int = 6,
    control: JobControl | None = None,
) -> tuple[bool, int, str]:
    if destination.exists() and destination.stat().st_size > 0:
        if _valid_image(destination):
            return True, 0, ""
        destination.unlink(missing_ok=True)

    temporary = destination.with_name(destination.name + ".part")
    last_error = ""
    for attempt in range(1, tries + 1):
        if control is not None:
            control.wait_ready()
        try:
            session = _image_session()
            with session.get(
                url,
                headers={"Referer": referer},
                timeout=(15, 120),
                stream=True,
            ) as response:
                if response.status_code != 200:
                    last_error = f"HTTP {response.status_code}"
                    if response.status_code in (403, 429, 500, 502, 503, 504):
                        retry_after = response.headers.get("Retry-After")
                        if retry_after and retry_after.isdigit():
                            time.sleep(min(120, int(retry_after)))
                        elif response.status_code == 429:
                            time.sleep(min(90, 12 * attempt))
                        else:
                            time.sleep(min(45, 2 ** attempt))
                    else:
                        time.sleep(min(15, 2 ** attempt))
                    continue
                content_type = str(response.headers.get("Content-Type") or "").lower()
                if content_type and not content_type.startswith("image/"):
                    last_error = f"响应不是图片（{content_type}）"
                    time.sleep(min(20, 2 ** attempt))
                    continue
                expected = response.headers.get("Content-Length")
                written = 0
                with open(temporary, "wb") as handle:
                    for chunk in response.iter_content(chunk_size=131072):
                        if chunk:
                            if control:
                                control.wait_ready()
                                control.received(len(chunk))
                            handle.write(chunk)
                            written += len(chunk)
                if expected and written != int(expected):
                    last_error = f"大小不一致 {written}/{expected}"
                    temporary.unlink(missing_ok=True)
                    time.sleep(min(20, 2 ** attempt))
                    continue
                if not _valid_image(temporary):
                    last_error = "下载内容未通过图片校验"
                    temporary.unlink(missing_ok=True)
                    time.sleep(min(20, 2 ** attempt))
                    continue
                os.replace(temporary, destination)
                return True, written, ""
        except DownloadCancelled:
            temporary.unlink(missing_ok=True)
            raise
        except Exception as exc:  # noqa: BLE001
            last_error = f"{type(exc).__name__}: {exc}"
            temporary.unlink(missing_ok=True)
            if attempt < tries:
                time.sleep(min(45, 2 ** attempt) + random.random())
    return False, 0, last_error or "下载失败"


def _folder_owned_by_work(folder: Path, work_id: int) -> bool:
    metadata = folder / "metadata.json"
    if metadata.is_file():
        try:
            value = json.loads(metadata.read_text(encoding="utf-8"))
            if isinstance(value, dict) and value.get("id") is not None:
                return int(value["id"]) == work_id
        except Exception:
            pass
    images = _list_images(folder)
    if not images:
        return True
    for item in images[:8]:
        if str(work_id) in item.name:
            return True
    return False


def _choose_unique_folder(base: Path, work_id: int) -> Path:
    if not base.exists():
        return base
    if _folder_owned_by_work(base, work_id):
        return base
    candidate = base.with_name(f"{base.name}_{work_id}")
    counter = 2
    while candidate.exists() and not _folder_owned_by_work(candidate, work_id):
        candidate = base.with_name(f"{base.name}_{work_id}_{counter}")
        counter += 1
    return candidate


class DownloadManager:
    def __init__(
        self,
        db: Database,
        auth: AuthService,
        pixiv: PixivService,
    ) -> None:
        self.db = db
        self.auth = auth
        self.pixiv = pixiv
        self._condition = threading.Condition()
        self._stop_event = threading.Event()
        self._worker_threads: list[threading.Thread] = []
        self._submit_lock = threading.RLock()
        self._started = False
        self._queue_paused = threading.Event()
        self._controls: dict[str, JobControl] = {}
        self._globally_paused_jobs: set[str] = set()
        self._pending_lock=threading.RLock()
        self._batch_lock=threading.Lock()
        if self.db.get_cache("downloads.paused") is True:
            self._queue_paused.set()
            self._globally_paused_jobs.update(self.db.get_cache("downloads.global_ids") or [])

    # ----------------------------------------------------------- lifecycle

    def start(self) -> None:
        if self._started:
            return
        self._started = True
        recovered = self.db.requeue_interrupted_jobs()
        if recovered:
            logger.info("Requeued %s interrupted download jobs", recovered)
        self._worker_threads = []
        for index in range(max(1, MAX_PARALLEL_JOBS)):
            thread = threading.Thread(
                target=self._worker_loop,
                name=f"pixiv-download-worker-{index + 1}",
                daemon=True,
            )
            thread.start()
            self._worker_threads.append(thread)
        self._condition.acquire()
        try:
            self._condition.notify_all()
        finally:
            self._condition.release()

    def stop(self) -> None:
        self._stop_event.set()
        self._condition.acquire()
        try:
            self._condition.notify_all()
        finally:
            self._condition.release()

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            if self._queue_paused.is_set():
                with self._condition:
                    self._condition.wait(timeout=0.5)
                continue
            claimed = self._claim_job()
            if claimed is None:
                with self._condition:
                    self._condition.wait(timeout=1)
                continue
            job, control = claimed
            try:
                self._run_job(job, control)
            except Exception:  # noqa: BLE001
                logger.exception("Worker crashed while handling job %s", job.get("id"))
                try:
                    self.db.update_job(
                        job["id"],
                        status="failed",
                        error="下载任务发生内部错误，请重试",
                        finished_at=now_iso(),
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("Unable to persist worker failure")
                with self._submit_lock:
                    self._controls.pop(str(job.get("id")), None)
            time.sleep(0.2)

    def _claim_job(self) -> tuple[dict[str, Any], JobControl] | None:
        with self._submit_lock:
            if self._queue_paused.is_set():
                return None
            try:
                limit = int(load_settings().get("max_parallel_jobs") or 1)
            except (TypeError, ValueError):
                limit = 1
            limit = max(1, min(MAX_PARALLEL_JOBS, limit))
            if len(self._controls) >= limit:
                return None
            job = self.db.claim_next_queued_job()
            if job is None:
                return None
            job_id = str(job["id"])
            control = JobControl()
            self._controls[job_id] = control
            return job, control

    # ------------------------------------------------------------- queue state

    @property
    def queue_paused(self) -> bool:
        return self._queue_paused.is_set()

    def pause_all(self) -> None:
        self._queue_paused.set()
        self.db.set_cache("downloads.paused",True)
        with self._submit_lock:
            for job_id, control in list(self._controls.items()):
                job = self.db.get_job(job_id)
                if job and job.get("status") == "running":
                    control.pause()
                    self.db.update_job(job_id, status="paused")
                    self._globally_paused_jobs.add(job_id)
            self.db.set_cache("downloads.global_ids",sorted(self._globally_paused_jobs))
        with self._condition:
            self._condition.notify_all()

    def resume_all(self) -> None:
        self._queue_paused.clear()
        with self._submit_lock:
            paused = list(self._globally_paused_jobs)
            self._globally_paused_jobs.clear()
            for job_id in paused:
                control = self._controls.get(job_id)
                job = self.db.get_job(job_id)
                if control is not None and job and job.get("status") == "paused":
                    control.resume()
                    self.db.update_job(job_id, status="running")
                elif job and job["status"]=="paused":
                    self.db.update_job(job_id,status="queued")
            self.db.set_cache("downloads.paused",False)
            self.db.set_cache("downloads.global_ids",[])
        with self._condition:
            self._condition.notify_all()

    def pause_job(self, job_id: str) -> dict[str, Any]:
        with self._submit_lock:
            job = self.db.get_job(job_id)
            control = self._controls.get(job_id)
        if job is None:
            raise AppError("下载任务不存在", code="not_found", status_code=404)
        if job.get("status") == "paused":
            return job
        if job.get("status") != "running" or control is None:
            raise AppError("只能暂停正在下载的任务", code="invalid_job_state")
        control.pause()
        self.db.update_job(job_id, status="paused")
        return self.db.get_job(job_id) or job

    def resume_job(self, job_id: str) -> dict[str, Any]:
        with self._submit_lock:
            job = self.db.get_job(job_id)
            control = self._controls.get(job_id)
        if job is None:
            raise AppError("下载任务不存在", code="not_found", status_code=404)
        if job.get("status") == "running":
            return job
        if job.get("status")=="paused" and control is None:
            self._globally_paused_jobs.discard(job_id)
            self.db.update_job(job_id,status="queued")
            with self._condition:
                self._condition.notify_all()
            return self.db.get_job(job_id) or job
        if job.get("status") != "paused":
            raise AppError("只能继续已暂停的任务", code="invalid_job_state")
        self._globally_paused_jobs.discard(job_id)
        control.resume()
        self.db.update_job(job_id, status="running")
        return self.db.get_job(job_id) or job

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        with self._submit_lock:
            job = self.db.get_job(job_id)
            control = self._controls.get(job_id)
        if job is None:
            raise AppError("下载任务不存在", code="not_found", status_code=404)
        status = str(job.get("status") or "")
        if status not in ("queued", "running", "paused"):
            raise AppError("该任务已经结束，无法取消", code="invalid_job_state")
        if control is not None:
            control.cancel()
        self._globally_paused_jobs.discard(job_id)
        self.db.update_job(
            job_id,
            status="cancelled",
            error="已取消",
            finished_at=now_iso(),
        )
        with self._condition:
            self._condition.notify_all()
        return self.db.get_job(job_id) or job

    def move_job(self, job_id: str, direction: str) -> None:
        if direction not in ("up", "down"):
            raise AppError("方向只能是 up 或 down", code="invalid_direction")
        if not self.db.move_queued_job(job_id, direction):
            raise AppError("无法调整该任务的位置", code="invalid_job_state")

    # ------------------------------------------------------------- public API

    def submit(self, work_id: int, *, allow_ugoira: bool = True) -> dict[str, Any]:
        with self._submit_lock:
            detail = self.pixiv.get_work_detail(work_id)
            if int(detail.get("illust_type") or 0) == 2:
                if not allow_ugoira:
                    raise AppError(
                        "动图需要到“动图”下载区单独下载，不支持静态批量下载",
                        code="unsupported_work_type",
                    )
                return self._submit_ugoira_locked(work_id, detail)
            active = self.db.find_active_job(work_id)
            if active is not None:
                return {
                    "job": active,
                    "already_downloaded": False,
                    "library": self.db.get_library_item(work_id),
                }
            library = self.db.get_library_item(work_id)
            if library is not None:
                folder = Path(str(library.get("folder") or ""))
                if folder.is_dir() and len(_list_images(folder)) >= int(
                    detail.get("page_count") or 0
                ):
                    return {
                        "job": None,
                        "already_downloaded": True,
                        "library": library,
                    }
            settings = load_settings()
            if library is not None and library.get("folder"):
                folder = Path(str(library["folder"]))
            else:
                author_info = {
                    "id": int(detail.get("author_id") or 0),
                    "name": str(detail.get("author_name") or ""),
                }
                base = build_work_folder(
                    settings,
                    detail,
                    author_info,
                    self.pixiv.work_index(int(detail.get("author_id") or 0), work_id),
                )
                folder = _choose_unique_folder(base, work_id)
            job_id = uuid.uuid4().hex[:12]
            job = {
                "id": job_id,
                "work_id": work_id,
                "author_id": int(detail.get("author_id") or 0),
                "title": str(detail.get("title") or ""),
                "folder": str(folder),
                "kind": "illust",
                "status": "queued",
                "total_pages": int(detail.get("page_count") or 0),
                "done_pages": 0,
                "failed_pages": 0,
                "total_bytes": 0,
                "error": "",
                "created_at": now_iso(),
                "started_at": None,
                "finished_at": None,
            }
            self.db.create_job(job)
            with self._condition:
                self._condition.notify_all()
            return {
                "job": job,
                "already_downloaded": False,
                "library": library,
            }

    def _submit_ugoira_locked(
        self, work_id: int, detail: dict[str, Any]
    ) -> dict[str, Any]:
        active = self.db.find_active_job(work_id)
        if active is not None:
            return {
                "job": active,
                "already_downloaded": False,
                "library": self.db.get_library_item(work_id),
            }
        library = self.db.get_library_item(work_id)
        if library is not None and str(library.get("kind") or "") == "ugoira":
            animation = Path(str(library.get("animation_path") or ""))
            archive = Path(str(library.get("archive_path") or ""))
            if animation.is_file() and archive.is_file():
                return {
                    "job": None,
                    "already_downloaded": True,
                    "library": library,
                }
        settings = load_settings()
        if library is not None and library.get("folder"):
            folder = Path(str(library["folder"]))
        else:
            author_info = {
                "id": int(detail.get("author_id") or 0),
                "name": str(detail.get("author_name") or ""),
            }
            base = build_work_folder(
                settings,
                detail,
                author_info,
                self.pixiv.work_index(int(detail.get("author_id") or 0), work_id),
            )
            folder = _choose_unique_folder(base, work_id)
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "work_id": work_id,
            "author_id": int(detail.get("author_id") or 0),
            "title": str(detail.get("title") or ""),
            "folder": str(folder),
            "kind": "ugoira",
            "status": "queued",
            "total_pages": 0,
            "done_pages": 0,
            "failed_pages": 0,
            "total_bytes": 0,
            "error": "",
            "created_at": now_iso(),
            "started_at": None,
            "finished_at": None,
        }
        self.db.create_job(job)
        with self._condition:
            self._condition.notify_all()
        return {
            "job": job,
            "already_downloaded": False,
            "library": library,
        }

    def pending(self, add=None, remove=None):
        with self._pending_lock:
            current = self.db.get_cache("downloads.pending") or []
            if add or remove:
                drop=set(remove or [])
                current=[i for i in dict.fromkeys([*current,*(add or [])]) if i>0 and i not in drop]
                if len(current)>20000:
                    raise AppError("待提交作品超过 20000 项，请先处理已有任务",code="too_many_works")
                self.db.set_cache("downloads.pending",current)
            return current

    def submit_staged(self, work_ids):
        with self._batch_lock:
            remaining=set(self.pending())
            ids=[i for i in dict.fromkeys(work_ids) if i in remaining]
            if not ids:
                return dict(submitted=0,skipped=len(work_ids),failed=0,results=[
                    dict(work_id=i,ok=True,job=None,already_downloaded=True,error=None) for i in work_ids])
            result=self.submit_many(ids)
            self.pending(remove=[r["work_id"] for r in result["results"] if r["ok"]])
            return result

    def submit_many(self, work_ids: list[int]) -> dict[str, Any]:
        unique: list[int] = []
        seen: set[int] = set()
        for raw in work_ids:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value <= 0 or value in seen:
                continue
            seen.add(value)
            unique.append(value)
        if not unique:
            raise AppError("没有可下载的作品", code="invalid_work_ids")
        if len(unique) > 100:
            raise AppError("单次批量下载不能超过 100 期", code="too_many_works")
        results: list[dict[str, Any]] = []
        submitted = 0
        skipped = 0
        failed = 0
        blocked = ""
        for work_id in unique:
            if blocked:
                results.append(dict(work_id=work_id,ok=False,job=None,already_downloaded=False,error=blocked))
                failed += 1
                continue
            try:
                result = self.submit(work_id, allow_ugoira=False)
                job = result.get("job")
                if job is not None:
                    submitted += 1
                elif result.get("already_downloaded"):
                    skipped += 1
                results.append(
                    {
                        "work_id": work_id,
                        "ok": True,
                        "job": job,
                        "already_downloaded": bool(result.get("already_downloaded")),
                        "error": None,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                failed += 1
                message = exc.message if isinstance(exc, AppError) else f"{type(exc).__name__}: {exc}"
                if "429" in message or getattr(exc,"status_code",None)==429:
                    blocked="429 请求过于频繁，请稍后继续提交"
                    message=blocked
                elif isinstance(exc,(OSError,requests.ConnectionError,requests.Timeout)):
                    blocked="连接中断，请联网后继续提交"
                    message=blocked
                results.append(
                    {
                        "work_id": work_id,
                        "ok": False,
                        "job": None,
                        "already_downloaded": False,
                        "error": message,
                    }
                )
        return {
            "results": results,
            "submitted": submitted,
            "skipped": skipped,
            "failed": failed,
        }

    def retry(self, job_id: str) -> dict[str, Any]:
        with self._submit_lock:
            if job_id in self._controls:
                raise AppError(
                    "该任务还在停止中，请稍后再试",
                    code="job_stopping",
                    status_code=409,
                )
            job = self.db.get_job(job_id)
            if job is None:
                raise AppError("下载任务不存在", code="not_found", status_code=404)
            if job.get("status") in ("queued", "running", "paused"):
                return job
            active = self.db.find_active_job(int(job["work_id"]))
            if active is not None:
                raise AppError(
                    "该作品已经有一个下载任务在进行中",
                    code="download_in_progress",
                    status_code=409,
                )
            self.db.clear_cache_prefix(f"pages:{int(job['work_id'])}")
            self.db.update_job(
                job_id,
                status="queued",
                error="",
                done_pages=0,
                failed_pages=0,
                total_bytes=0,
                started_at=None,
                finished_at=None,
                queue_order=self.db.next_queue_order(),
            )
            with self._condition:
                self._condition.notify_all()
            return self.db.get_job(job_id) or job

    def get_jobs(self) -> list[dict[str, Any]]:
        jobs=self.db.list_jobs()
        for job in jobs:
            control=self._controls.get(job["id"])
            if control and job["status"]=="running":
                job.update(control.metrics(job["done_pages"],job["total_pages"]))
        return jobs

    def auto_download_works(self, works: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not load_settings().get("auto_download_enabled"):
            return []
        results: list[dict[str, Any]] = []
        for item in works:
            try:
                work_id = int(item.get("id") or item.get("work_id") or 0)
            except (TypeError, ValueError):
                continue
            if not work_id:
                continue
            try:
                result = self.submit(work_id, allow_ugoira=True)
                results.append(
                    {
                        "work_id": work_id,
                        "ok": True,
                        "job": result.get("job"),
                        "already_downloaded": bool(result.get("already_downloaded")),
                    }
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("Auto download failed for work %s", work_id)
                message = (
                    exc.message
                    if isinstance(exc, AppError)
                    else f"{type(exc).__name__}: {exc}"
                )
                results.append(
                    {
                        "work_id": work_id,
                        "ok": False,
                        "error": message,
                    }
                )
        return results

    # ---------------------------------------------------------- job execution

    def _run_job(self, job: dict[str, Any], control: JobControl) -> None:
        job_id = str(job["id"])
        work_id = int(job["work_id"])
        with self._submit_lock:
            self._controls[job_id] = control
        self.db.update_job(
            job_id,
            status="paused" if control.paused else "running",
            started_at=now_iso(),
            finished_at=None,
            error="",
            done_pages=0,
            failed_pages=0,
            total_bytes=0,
        )
        try:
            control.wait_ready()
            if str(job.get("kind") or "illust") == "ugoira":
                self._run_ugoira_job(job, control)
                return
            detail = self.pixiv.get_work_detail(work_id)
            if int(detail.get("illust_type") or 0) == 2:
                raise AppError(
                    "动态作品（ugoira）暂不支持自动下载",
                    code="unsupported_work_type",
                )
            pages = self.pixiv.get_work_pages(work_id)
            if not pages:
                raise PixivError("没有获取到该作品的页面列表")
            folder = Path(str(job.get("folder") or ""))
            if not str(folder):
                settings = load_settings()
                base = build_work_folder(
                    settings,
                    detail,
                    {
                        "id": int(detail.get("author_id") or 0),
                        "name": str(detail.get("author_name") or ""),
                    },
                    self.pixiv.work_index(int(detail.get("author_id") or 0), work_id),
                )
                folder = _choose_unique_folder(base, work_id)
            folder.mkdir(parents=True, exist_ok=True)

            all_names = self._page_filenames(work_id, pages)
            specs: list[tuple[int, str, Path]] = []
            existing_ok = 0
            existing_bytes = 0
            for index, page in enumerate(pages, 1):
                url = str((page.get("urls") or {}).get("original") or "")
                if not url:
                    continue
                destination = folder / all_names[index - 1]
                if destination.exists() and _valid_image(destination):
                    existing_ok += 1
                    existing_bytes += destination.stat().st_size
                else:
                    if destination.exists():
                        destination.unlink(missing_ok=True)
                    specs.append((index, url, destination))

            self.db.update_job(
                job_id,
                folder=str(folder),
                total_pages=len(pages),
                done_pages=existing_ok,
                total_bytes=existing_bytes,
            )
            logger.info(
                "Job %s work=%s pages=%s missing=%s folder=%s",
                job_id,
                work_id,
                len(pages),
                len(specs),
                folder,
            )
            if len(pages) != int(detail.get("page_count") or len(pages)):
                logger.warning(
                    "Page count mismatch for work %s: metadata=%s pages=%s",
                    work_id,
                    detail.get("page_count"),
                    len(pages),
                )

            settings = load_settings()
            workers = max(1, min(32, int(settings.get("image_concurrency") or 8)))
            errors: list[str] = []
            downloaded_ok = 0
            downloaded_bytes = 0
            done_pages = existing_ok
            total_bytes = existing_bytes
            referer = f"https://www.pixiv.net/artworks/{work_id}"

            if specs:
                control.wait_ready()
                with concurrent.futures.ThreadPoolExecutor(
                    max_workers=workers, thread_name_prefix="pixiv-img"
                ) as pool:
                    future_map = {
                        pool.submit(
                            _download_image, url, destination, referer, 6, control
                        ): (
                            index,
                            destination,
                        )
                        for index, url, destination in specs
                    }
                    for future in concurrent.futures.as_completed(future_map):
                        index, destination = future_map[future]
                        try:
                            ok, byte_count, error = future.result()
                        except DownloadCancelled:
                            continue
                        except Exception as exc:  # noqa: BLE001
                            ok, byte_count, error = False, 0, f"{type(exc).__name__}: {exc}"
                        if ok:
                            downloaded_ok += 1
                            done_pages += 1
                            downloaded_bytes += byte_count
                            total_bytes += byte_count
                        else:
                            errors.append(f"第 {index} 页：{error}")
                        self.db.update_job(
                            job_id,
                            done_pages=done_pages,
                            failed_pages=len(errors),
                            total_bytes=total_bytes,
                        )

            if control.cancelled:
                raise DownloadCancelled()

            # The individual download path already verifies each new file, but
            # re-check the complete set so a resumed directory is trustworthy too.
            invalid_files: list[str] = []
            for name in all_names:
                path = folder / name
                if not path.is_file() or not _valid_image(path):
                    invalid_files.append(name)
            if invalid_files:
                errors.extend(f"文件校验失败：{name}" for name in invalid_files[:20])

            actual_images = _list_images(folder)
            total_bytes = sum(item.stat().st_size for item in actual_images)
            done_pages = len([name for name in all_names if (folder / name).is_file()])
            if errors:
                raise AppError(
                    f"{len(errors)} 个页面未能成功下载。" + "；".join(errors[:3]),
                    code="download_incomplete",
                    status_code=500,
                )
            if done_pages < len(pages):
                raise AppError(
                    f"只找到了 {done_pages}/{len(pages)} 张图片",
                    code="download_incomplete",
                    status_code=500,
                )
            metadata = {
                "id": work_id,
                "title": detail.get("title") or "",
                "author_id": detail.get("author_id") or 0,
                "author_name": detail.get("author_name") or "",
                "date_utc": detail.get("date_utc") or "",
                "page_count": len(pages),
                "x_restrict": detail.get("x_restrict") or 0,
                "illust_type": detail.get("illust_type") or 0,
                "ai_type": detail.get("ai_type") or 0,
                "tags": detail.get("tags") or [],
                "source_url": f"https://www.pixiv.net/artworks/{work_id}",
                "pages": [
                    {
                        "index": index,
                        "filename": all_names[index - 1],
                        "original_url": (page.get("urls") or {}).get("original") or "",
                    }
                    for index, page in enumerate(pages, 1)
                ],
                "downloaded_at": now_iso(),
                "app_version": APP_VERSION,
            }
            metadata_path = folder / "metadata.json"
            temporary_metadata = metadata_path.with_name("metadata.json.tmp")
            temporary_metadata.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporary_metadata, metadata_path)
            self.db.upsert_library(
                {
                    "work_id": work_id,
                    "author_id": int(detail.get("author_id") or 0),
                    "author_name": str(detail.get("author_name") or ""),
                    "title": str(detail.get("title") or ""),
                    "date_utc": str(detail.get("date_utc") or ""),
                    "folder": str(folder),
                    "page_count": len(pages),
                    "bytes": total_bytes,
                    "thumb_url": str(detail.get("thumb_url") or ""),
                    "x_restrict": int(detail.get("x_restrict") or 0),
                    "completed_at": now_iso(),
                }
            )
            self.db.update_job(
                job_id,
                status="completed",
                total_pages=len(pages),
                done_pages=len(pages),
                failed_pages=0,
                total_bytes=total_bytes,
                error="",
                finished_at=now_iso(),
            )
            logger.info("Job %s completed: %s images", job_id, len(pages))
        except DownloadCancelled:
            logger.info("Job %s cancelled", job_id)
            try:
                current = self.db.get_job(job_id) or {}
                self.db.update_job(
                    job_id,
                    status="cancelled",
                    error="已取消",
                    failed_pages=int(current.get("failed_pages") or 0),
                    finished_at=now_iso(),
                )
            except Exception:  # noqa: BLE001
                logger.exception("Unable to persist job cancellation")
        except Exception as exc:  # noqa: BLE001
            if control.cancelled:
                logger.info("Job %s stopped after cancellation", job_id)
                try:
                    self.db.update_job(
                        job_id,
                        status="cancelled",
                        error="已取消",
                        finished_at=now_iso(),
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("Unable to persist job cancellation")
                return
            message = exc.message if isinstance(exc, AppError) else f"{type(exc).__name__}: {exc}"
            logger.exception("Job %s failed", job_id)
            try:
                current = self.db.get_job(job_id) or {}
                self.db.update_job(
                    job_id,
                    status="failed",
                    error=message[:800],
                    failed_pages=int(current.get("failed_pages") or 0),
                    finished_at=now_iso(),
                )
            except Exception:  # noqa: BLE001
                logger.exception("Unable to persist job failure")
        finally:
            with self._submit_lock:
                self._controls.pop(job_id, None)
                self._globally_paused_jobs.discard(job_id)
            with self._condition:
                self._condition.notify_all()

    def _run_ugoira_job(self, job: dict[str, Any], control: JobControl) -> None:
        job_id = str(job["id"])
        work_id = int(job["work_id"])
        client = self.auth.client()
        try:
            detail = self.pixiv.get_work_detail(work_id)
            meta = client.ugoira_meta(work_id)
            raw_frames = meta.get("frames")
            if not isinstance(raw_frames, list) or not raw_frames:
                raise PixivError("动图没有帧数据")
            frames_meta = [item for item in raw_frames if isinstance(item, dict)]
            if not frames_meta:
                raise PixivError("动图帧信息格式异常")
            source_url = str(meta.get("originalSrc") or meta.get("src") or "")
            if not source_url:
                raise PixivError("动图下载地址缺失")

            folder = Path(str(job.get("folder") or ""))
            if not str(folder):
                settings = load_settings()
                base = build_work_folder(
                    settings,
                    detail,
                    {
                        "id": int(detail.get("author_id") or 0),
                        "name": str(detail.get("author_name") or ""),
                    },
                    self.pixiv.work_index(int(detail.get("author_id") or 0), work_id),
                )
                folder = _choose_unique_folder(base, work_id)
            folder.mkdir(parents=True, exist_ok=True)
            archive_path = folder / f"{work_id}_ugoira.zip"
            animation_path = folder / f"{work_id}_ugoira.webp"
            referer = f"https://www.pixiv.net/artworks/{work_id}"
            self.db.update_job(
                job_id,
                folder=str(folder),
                total_pages=len(frames_meta),
                done_pages=0,
                failed_pages=0,
                error="",
            )
            ok, archive_bytes, error = _download_ugoira_archive(
                client, source_url, archive_path, referer, control
            )
            if not ok:
                raise AppError(
                    f"动图压缩包下载失败：{error}",
                    code="ugoira_download_failed",
                    status_code=500,
                )
            self.db.update_job(
                job_id,
                total_bytes=archive_bytes,
            )

            def on_frame(done: int) -> None:
                self.db.update_job(job_id, done_pages=done)

            info = _build_ugoira_animation(
                archive_path,
                frames_meta,
                animation_path,
                control,
                on_frame,
            )
            control.wait_ready()
            total_bytes = archive_path.stat().st_size + animation_path.stat().st_size
            metadata = {
                "id": work_id,
                "kind": "ugoira",
                "title": detail.get("title") or "",
                "author_id": detail.get("author_id") or 0,
                "author_name": detail.get("author_name") or "",
                "date_utc": detail.get("date_utc") or "",
                "x_restrict": detail.get("x_restrict") or 0,
                "illust_type": 2,
                "ai_type": detail.get("ai_type") or 0,
                "tags": detail.get("tags") or [],
                "source_url": referer,
                "frame_count": info["frame_count"],
                "duration_ms": info["duration_ms"],
                "width": info["width"],
                "height": info["height"],
                "archive_filename": archive_path.name,
                "animation_filename": animation_path.name,
                "frames": [
                    {
                        "file": str(item.get("file") or ""),
                        "delay": int(item.get("delay") or 50),
                    }
                    for item in frames_meta
                ],
                "downloaded_at": now_iso(),
                "app_version": APP_VERSION,
            }
            metadata_path = folder / "metadata.json"
            temporary_metadata = metadata_path.with_name("metadata.json.tmp")
            temporary_metadata.write_text(
                json.dumps(metadata, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            os.replace(temporary_metadata, metadata_path)
            self.db.upsert_library(
                {
                    "work_id": work_id,
                    "kind": "ugoira",
                    "author_id": int(detail.get("author_id") or 0),
                    "author_name": str(detail.get("author_name") or ""),
                    "title": str(detail.get("title") or ""),
                    "date_utc": str(detail.get("date_utc") or ""),
                    "folder": str(folder),
                    "page_count": info["frame_count"],
                    "bytes": total_bytes,
                    "thumb_url": str(detail.get("thumb_url") or ""),
                    "x_restrict": int(detail.get("x_restrict") or 0),
                    "animation_path": str(animation_path),
                    "archive_path": str(archive_path),
                    "frame_count": info["frame_count"],
                    "duration_ms": info["duration_ms"],
                    "width": info["width"],
                    "height": info["height"],
                    "completed_at": now_iso(),
                }
            )
            self.db.update_job(
                job_id,
                status="completed",
                total_pages=info["frame_count"],
                done_pages=info["frame_count"],
                failed_pages=0,
                total_bytes=total_bytes,
                error="",
                finished_at=now_iso(),
            )
            logger.info(
                "Job %s ugoira completed: work=%s frames=%s size=%s",
                job_id,
                work_id,
                info["frame_count"],
                total_bytes,
            )
        finally:
            client.close()

    @staticmethod
    def _page_filenames(work_id: int, pages: list[dict[str, Any]]) -> list[str]:
        names: list[str] = []
        used: set[str] = set()
        for index, page in enumerate(pages, 1):
            url = str((page.get("urls") or {}).get("original") or "")
            fallback = f"{work_id}_p{index - 1:03d}.jpg"
            name = safe_image_filename(url, fallback)
            if name in used:
                name = f"{index:03d}_{name}"
            used.add(name)
            names.append(name)
        return names
