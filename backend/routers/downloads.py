from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from ..runtime import downloads

router = APIRouter(prefix="/api/v1/downloads", tags=["downloads"])


class DownloadRequest(BaseModel):
    work_id: int


class BatchDownloadRequest(BaseModel):
    staged: bool = False
    work_ids: list[int]


class MoveRequest(BaseModel):
    direction: str


def _job_payload(job: dict | None) -> dict | None:
    if job is None:
        return None
    folder = str(job.get("folder") or "")
    return {
        **job,
        "work_url": f"https://www.pixiv.net/artworks/{job.get('work_id')}",
        "folder_exists": bool(folder and Path(folder).is_dir()),
    }


@router.post("")
@router.post("/")
def create_download(payload: DownloadRequest):
    result = downloads.submit(payload.work_id)
    return {
        "job": _job_payload(result.get("job")),
        "already_downloaded": bool(result.get("already_downloaded")),
        "library": result.get("library"),
    }


@router.post("/batch")
def create_download_batch(payload: BatchDownloadRequest):
    result = downloads.submit_staged(payload.work_ids) if payload.staged else downloads.submit_many(payload.work_ids)
    for item in result["results"]:
        item["job"] = _job_payload(item.get("job"))
    return result


@router.get("/pending/list")
def list_pending():
    return {"ids":downloads.pending()}


@router.post("/pending/stage")
def stage_batch(payload: BatchDownloadRequest):
    return {"ids":downloads.pending(add=payload.work_ids)}


@router.post("/pending/discard")
def discard_batch(payload: BatchDownloadRequest):
    return {"ids":downloads.pending(remove=payload.work_ids)}


@router.post("/queue/pause")
def pause_queue():
    downloads.pause_all()
    return {"queue_paused": downloads.queue_paused}


@router.post("/queue/resume")
def resume_queue():
    downloads.resume_all()
    return {"queue_paused": downloads.queue_paused}


@router.get("")
@router.get("/")
def list_downloads():
    return {
        "jobs": [_job_payload(job) for job in downloads.get_jobs()],
        "queue_paused": downloads.queue_paused,
    }


@router.get("/{job_id}")
def get_download(job_id: str):
    from ..runtime import db

    job = db.get_job(job_id)
    if job is None:
        from ..errors import AppError

        raise AppError("下载任务不存在", code="not_found", status_code=404)
    return _job_payload(job)


@router.post("/{job_id}/retry")
def retry_download(job_id: str):
    job = downloads.retry(job_id)
    return {"job": _job_payload(job)}


@router.post("/{job_id}/pause")
def pause_download(job_id: str):
    job = downloads.pause_job(job_id)
    return {"job": _job_payload(job)}


@router.post("/{job_id}/resume")
def resume_download(job_id: str):
    job = downloads.resume_job(job_id)
    return {"job": _job_payload(job)}


@router.post("/{job_id}/cancel")
def cancel_download(job_id: str):
    job = downloads.cancel_job(job_id)
    return {"job": _job_payload(job)}


@router.post("/{job_id}/move")
def move_download(job_id: str, payload: MoveRequest):
    downloads.move_job(job_id, payload.direction)
    return {"ok": True}

