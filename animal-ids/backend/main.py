from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

import models  # noqa: F401
from config import settings
from database import AsyncSessionLocal, Base, engine
from models import Camera
from routers import alerts, cameras, events, stream, videos
from ws_router import router as ws_router

import services.notifications  # noqa: F401 — register Celery tasks


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(Camera).limit(1))
        if res.scalar_one_or_none() is None:
            session.add(
                Camera(
                    name="Demo field cam",
                    location_lat=40.4259,
                    location_lng=-86.9081,
                    stream_url=None,
                    zone_polygon=None,
                )
            )
            await session.commit()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="Animal IDS", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(cameras.router)
    app.include_router(events.router)
    app.include_router(alerts.router)
    app.include_router(videos.router)
    app.include_router(stream.router)
    app.include_router(ws_router, prefix="/ws")

    @app.get("/meta/config")
    async def meta_config() -> dict:
        return {
            "yolo_weights": settings.YOLO_WEIGHTS,
            "video_min_confidence": settings.VIDEO_MIN_CONFIDENCE,
            "video_frame_stride": settings.VIDEO_FRAME_STRIDE,
            "video_max_frames_sample": settings.VIDEO_MAX_FRAMES_SAMPLE,
            "min_confidence_intrusion": settings.MIN_CONFIDENCE,
        }

    dist_root = Path(__file__).resolve().parent / "frontend_dist"
    assets_dir = dist_root / "assets"
    index_html = dist_root / "index.html"
    if assets_dir.is_dir():
        app.mount(
            "/assets",
            StaticFiles(directory=str(assets_dir)),
            name="assets",
        )

    if index_html.is_file():

        @app.get("/")
        async def serve_spa_root() -> FileResponse:
            return FileResponse(index_html)

    else:

        @app.get("/")
        async def root_stub() -> dict:
            return {
                "service": "Animal IDS API",
                "docs": "/docs",
                "hint": "Build the frontend into frontend_dist (with index.html) for SPA serving.",
            }

    return app


app = create_app()
