from __future__ import annotations

from fastapi import APIRouter

from ..network import manager

router = APIRouter(prefix="/api/v1/network", tags=["network"])


@router.get("/status")
def network_status():
    return manager.status()


@router.post("/refresh")
def refresh_network():
    return manager.refresh()
