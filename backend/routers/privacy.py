from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import load_settings, public_settings, save_settings
from ..errors import AppError
from ..privacy import hash_pin, normalize_pin, pin_is_set, verify_pin
from .settings import _settings_lock

router = APIRouter(prefix="/api/v1/privacy", tags=["privacy"])


class PinPayload(BaseModel):
    pin: str
    current_pin: str = ""


class PinRequest(BaseModel):
    current_pin: str = ""
    pin: str


class RemovePinRequest(BaseModel):
    current_pin: str = ""


@router.get("/status")
def privacy_status():
    with _settings_lock:
        settings = load_settings()
    return {
        "pin_set": pin_is_set(settings),
        "lock_on_start": bool(settings.get("privacy_lock")),
    }


@router.post("/verify")
def verify_privacy_pin(payload: PinPayload):
    with _settings_lock:
        settings = load_settings()
    if not pin_is_set(settings):
        return {"ok": True, "pin_set": False}
    try:
        pin = normalize_pin(payload.pin)
    except ValueError:
        return {"ok": False, "pin_set": True}
    ok = verify_pin(
        pin,
        str(settings.get("privacy_pin_salt") or ""),
        str(settings.get("privacy_pin_hash") or ""),
    )
    if ok:
        from ..runtime import rotation
        if rotation.private.is_set():
            rotation.execute("unlock")
    return {"ok": ok, "pin_set": True}


@router.post("/pin")
def set_privacy_pin(payload: PinRequest):
    try:
        pin = normalize_pin(payload.pin)
    except ValueError as exc:
        raise AppError(str(exc), code="invalid_privacy_pin", status_code=400) from exc
    with _settings_lock:
        settings = load_settings()
        if pin_is_set(settings):
            try:
                current = normalize_pin(payload.current_pin)
            except ValueError as exc:
                raise AppError(
                    "请输入当前隐私 PIN",
                    code="invalid_privacy_pin",
                    status_code=400,
                ) from exc
            if not verify_pin(
                current,
                str(settings.get("privacy_pin_salt") or ""),
                str(settings.get("privacy_pin_hash") or ""),
            ):
                raise AppError(
                    "当前隐私 PIN 不正确",
                    code="invalid_privacy_pin",
                    status_code=403,
                )
        pin_hash, pin_salt = hash_pin(pin)
        settings["privacy_pin_hash"] = pin_hash
        settings["privacy_pin_salt"] = pin_salt
        saved = save_settings(settings)
    return {
        "ok": True,
        "pin_set": True,
        "settings": public_settings(saved),
    }


@router.post("/remove")
def remove_privacy_pin(payload: RemovePinRequest):
    with _settings_lock:
        settings = load_settings()
        if pin_is_set(settings):
            try:
                current = normalize_pin(payload.current_pin)
            except ValueError as exc:
                raise AppError(
                    "请输入当前隐私 PIN",
                    code="invalid_privacy_pin",
                    status_code=400,
                ) from exc
            if not verify_pin(
                current,
                str(settings.get("privacy_pin_salt") or ""),
                str(settings.get("privacy_pin_hash") or ""),
            ):
                raise AppError(
                    "当前隐私 PIN 不正确",
                    code="invalid_privacy_pin",
                    status_code=403,
                )
        settings["privacy_pin_hash"] = ""
        settings["privacy_pin_salt"] = ""
        settings["privacy_lock"] = False
        saved = save_settings(settings)
    return {
        "ok": True,
        "pin_set": False,
        "settings": public_settings(saved),
    }
