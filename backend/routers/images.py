from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from ..runtime import images

router = APIRouter(prefix="/api/v1/image", tags=["image"])


@router.get("")
def proxy_image(url: str = Query(...)):
    path, media_type = images.get_image(url)
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )
