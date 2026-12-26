from __future__ import annotations

from fastapi import APIRouter

from ..runtime import auth

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.get("/status")
def auth_status(force: bool = False):
    return auth.status(force=force)


@router.post("/login/start")
def auth_login_start():
    state = auth.start_edge_login()
    return {"login": state}


@router.post("/login/cancel")
def auth_login_cancel():
    state = auth.cancel_edge_login()
    return {"login": state}


@router.post("/logout")
def auth_logout():
    return auth.logout()

