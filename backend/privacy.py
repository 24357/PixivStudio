from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Any

PIN_RE = re.compile(r"^\d{4,10}$")
PBKDF2_ITERATIONS = 200_000


def normalize_pin(raw: Any) -> str:
    value = str(raw or "").strip()
    if not PIN_RE.match(value):
        raise ValueError("隐私 PIN 必须是 4 到 10 位数字")
    return value


def hash_pin(pin: str, salt_hex: str = "") -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", pin.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return digest.hex(), salt.hex()


def verify_pin(pin: str, salt_hex: str, hash_hex: str) -> bool:
    if not salt_hex or not hash_hex:
        return False
    try:
        salt = bytes.fromhex(salt_hex)
        digest = hashlib.pbkdf2_hmac(
            "sha256", pin.encode("utf-8"), salt, PBKDF2_ITERATIONS
        ).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, hash_hex)


def pin_is_set(settings: dict[str, Any]) -> bool:
    return bool(
        str(settings.get("privacy_pin_hash") or "").strip()
        and str(settings.get("privacy_pin_salt") or "").strip()
    )
