from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from .config import APP_NAME, APP_VERSION, LOG_DIR, WEB_DIST
from .errors import AppError
from .routers import (
    auth as auth_router,
    authors as authors_router,
    bookmarks as bookmarks_router,
    downloads as downloads_router,
    feed as feed_router,
    following as following_router,
    images as images_router,
    library as library_router,
    media as media_router,
    network as network_router,
    privacy as privacy_router,
    rankings as rankings_router,
    search as search_router,
    settings as settings_router,
    system as system_router,
    update as update_router,
    ugoira as ugoira_router,
    wallpaper as wallpaper_router,
    works as works_router,
)
from .runtime import downloads, feed, network

logger = logging.getLogger(__name__)


def configure_logging() -> None:
    root = logging.getLogger()
    if getattr(root, "_pixivstudio_configured", False):
        return
    root.setLevel(logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    log_path = LOG_DIR / "app.log"
    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=4 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)
    if not getattr(sys, "frozen", False):
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        root.addHandler(console)
    root._pixivstudio_configured = True  # type: ignore[attr-defined]


@asynccontextmanager
async def lifespan(_: FastAPI):
    configure_logging()
    network.start()
    downloads.start()
    feed.start()
    from . import patrol
    patrol.start()
    try:
        yield
    finally:
        patrol.stop()
        feed.stop()
        downloads.stop()
        network.stop()


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(
        title=APP_NAME,
        version=APP_VERSION,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(_: Request, exc: RequestValidationError):
        logger.info("Request validation error: %s", exc.errors())
        return JSONResponse(
            status_code=422,
            content={"detail": "请求参数无效", "code": "validation_error"},
        )

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "应用内部发生错误，请查看日志或重试",
                "code": "internal_error",
            },
        )

    app.include_router(auth_router.router)
    app.include_router(authors_router.router)
    app.include_router(works_router.router)
    app.include_router(downloads_router.router)
    app.include_router(following_router.router)
    app.include_router(rankings_router.router)
    app.include_router(feed_router.router)
    app.include_router(search_router.router)
    app.include_router(bookmarks_router.router)
    app.include_router(library_router.router)
    app.include_router(media_router.router)
    app.include_router(network_router.router)
    app.include_router(privacy_router.router)
    app.include_router(settings_router.router)
    app.include_router(system_router.router)
    app.include_router(update_router.router)
    app.include_router(images_router.router)
    app.include_router(ugoira_router.router)
    app.include_router(wallpaper_router.router)

    web_root = WEB_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            return JSONResponse(
                status_code=404,
                content={"detail": "API 路径不存在", "code": "not_found"},
            )
        index = web_root / "index.html"
        if not index.is_file():
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "前端尚未构建，请先运行 npm run build",
                    "code": "frontend_not_built",
                },
            )
        if full_path:
            candidate = (web_root / full_path).resolve()
            try:
                candidate.relative_to(web_root)
            except ValueError:
                candidate = None
            if candidate is not None and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-store"})

    return app


app = create_app()
