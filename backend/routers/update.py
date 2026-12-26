from __future__ import annotations

from fastapi import APIRouter, Body

from .. import update_service
from ..errors import AppError

router = APIRouter(prefix="/api/v1/update", tags=["update"])


@router.get("/check")
def check_update(force: bool = False):
    return update_service.manager.check(force=force)


@router.get("/state")
def update_state():
    return update_service.manager.state()


@router.post("/download")
def download_update():
    return update_service.manager.start_download()


@router.post("/skip")
def skip_update(payload: dict = Body(default={})):
    return update_service.manager.skip(str(payload.get("version") or ""))


@router.post("/skip/clear")
def clear_skipped_update():
    return update_service.manager.clear_skip()


@router.post("/install")
def install_update():
    if update_service.manager.state().get("download", {}).get("state") != "ready":
        raise AppError("请先下载更新包", code="update_not_ready")
    return update_service.manager.install()
