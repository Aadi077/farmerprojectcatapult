"""
Animal IDS CV engine: mock synthetic detections or live RTSP/device capture + YOLO.
"""

from __future__ import annotations

import asyncio
import logging
import os
import random
import time
from datetime import datetime, timezone

import httpx

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("cv_engine")

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000").rstrip("/")
YOLO_WEIGHTS = os.environ.get("YOLO_WEIGHTS", "yolov8n.pt")
CV_MODE = os.environ.get("CV_MODE", "mock").lower().strip()
CAMERA_STREAM_URL = os.environ.get("CAMERA_STREAM_URL", "").strip()
POST_INTERVAL_SECONDS = float(os.environ.get("POST_INTERVAL_SECONDS", "2"))
CAMERA_ID = int(os.environ.get("CAMERA_ID", "1"))

SPECIES_POOL = [
    "dog",
    "cat",
    "bird",
    "bear",
    "cow",
    "horse",
    "sheep",
    "elephant",
    "zebra",
    "giraffe",
    "deer",
    "fox",
]

COCO_ANIMALS = frozenset(
    {
        "bird",
        "cat",
        "dog",
        "horse",
        "sheep",
        "cow",
        "elephant",
        "bear",
        "zebra",
        "giraffe",
    }
)

_track_seq = 0


def _next_track_id() -> str:
    global _track_seq
    _track_seq += 1
    return f"track_{_track_seq:03d}"


def _jitter_lat_lng(base_lat: float, base_lng: float) -> tuple[float, float]:
    return (
        base_lat + random.uniform(-0.002, 0.002),
        base_lng + random.uniform(-0.002, 0.002),
    )


async def post_detection(client: httpx.AsyncClient, payload: dict) -> None:
    url = f"{BACKEND_URL}/events/process"
    try:
        r = await client.post(url, json=payload, timeout=15.0)
        if r.status_code >= 400:
            logger.warning("backend returned %s: %s", r.status_code, r.text[:500])
    except Exception as e:
        logger.warning("post to backend failed: %s", e)


def build_mock_payload() -> dict:
    lat0, lng0 = 40.4259, -86.9081
    lat, lng = _jitter_lat_lng(lat0, lng0)
    species = random.choice(SPECIES_POOL)
    return {
        "camera_id": CAMERA_ID,
        "species": species,
        "confidence": round(random.uniform(0.5, 0.95), 3),
        "location_lat": lat,
        "location_lng": lng,
        "track_id": _next_track_id(),
        "frame_timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bounding_box": [
            random.randint(0, 200),
            random.randint(0, 200),
            random.randint(200, 400),
            random.randint(200, 400),
        ],
    }


async def mock_loop() -> None:
    logger.info("CV engine MOCK mode — posting every %ss to %s", POST_INTERVAL_SECONDS, BACKEND_URL)
    async with httpx.AsyncClient() as client:
        while True:
            payload = build_mock_payload()
            await post_detection(client, payload)
            await asyncio.sleep(POST_INTERVAL_SECONDS)


async def live_loop() -> None:
    import cv2
    from ultralytics import YOLO

    if not CAMERA_STREAM_URL:
        logger.error("CAMERA_STREAM_URL is required for live mode")
        return

    src = CAMERA_STREAM_URL
    cap = cv2.VideoCapture(int(src)) if src.isdigit() else cv2.VideoCapture(src)
    if not cap.isOpened():
        logger.error("could not open stream: %s", src)
        return

    model = YOLO(YOLO_WEIGHTS)
    logger.info("CV engine LIVE mode — %s", src)

    async with httpx.AsyncClient() as client:
        frame_n = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                logger.warning("frame read failed, retrying…")
                await asyncio.sleep(0.5)
                continue
            frame_n += 1
            if frame_n % 3 != 0:
                continue
            results = model.predict(source=frame, conf=0.3, verbose=False)
            if not results or results[0].boxes is None:
                await asyncio.sleep(0.05)
                continue
            names = results[0].names or {}
            for box in results[0].boxes:
                cls_id = int(box.cls[0].item())
                conf = float(box.conf[0].item())
                raw = str(names.get(cls_id, "")).lower()
                if raw not in COCO_ANIMALS:
                    continue
                xyxy = box.xyxy[0].cpu().tolist()
                payload = {
                    "camera_id": CAMERA_ID,
                    "species": raw,
                    "confidence": conf,
                    "location_lat": 40.4259 + random.uniform(-0.001, 0.001),
                    "location_lng": -86.9081 + random.uniform(-0.001, 0.001),
                    "track_id": _next_track_id(),
                    "frame_timestamp": datetime.now(timezone.utc).strftime(
                        "%Y-%m-%dT%H:%M:%SZ"
                    ),
                    "bounding_box": [float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])],
                }
                await post_detection(client, payload)
            await asyncio.sleep(0.01)


async def main() -> None:
    if CV_MODE == "live":
        await live_loop()
    else:
        await mock_loop()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("stopped")
