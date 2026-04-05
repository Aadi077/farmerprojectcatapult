from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models import Alert, Camera, Event
from services import stream_tracks
from services.notifications import (
    send_email_notification,
    send_sms_notification,
    send_webhook_notification,
)
from websocket.manager import manager


@dataclass
class DetectionPayload:
    camera_id: int
    species: str
    confidence: float
    location_lat: float
    location_lng: float
    track_id: str | None
    frame_timestamp: str | None
    bounding_box: list[float] | None


_recent_fires: deque[tuple[float, float, float, float, str]] = deque(maxlen=256)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    )
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _point_in_polygon(lat: float, lng: float, polygon: list[dict[str, float]]) -> bool:
    if len(polygon) < 3:
        return True
    x, y = lng, lat
    pts = [(float(p["lng"]), float(p["lat"])) for p in polygon]
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i][0], pts[i][1]
        xj, yj = pts[j][0], pts[j][1]
        intersect = (xi > x) != (xj > x) and y < (yj - yi) * (x - xi) / (
            xj - xi + 1e-12
        ) + yi
        if intersect:
            inside = not inside
        j = i
    return inside


def _is_duplicate(species: str, lat: float, lng: float) -> bool:
    now = time.monotonic()
    cooldown = float(settings.DEDUP_COOLDOWN_SECONDS)
    dist_m = float(settings.DEDUP_DISTANCE_METERS)
    while _recent_fires and now - _recent_fires[0][0] > cooldown:
        _recent_fires.popleft()
    for ts, olat, olng, _, sp in _recent_fires:
        if now - ts > cooldown:
            continue
        if sp != species:
            continue
        if _haversine_m(lat, lng, olat, olng) <= dist_m:
            return True
    return False


def _record_fire(species: str, lat: float, lng: float, confidence: float) -> None:
    _recent_fires.append((time.monotonic(), lat, lng, confidence, species))


def build_alert_payload(
    event_id: int,
    camera: Camera,
    species: str,
    confidence: float,
    location_lat: float,
    location_lng: float,
    track_id: str | None,
) -> dict[str, Any]:
    return {
        "type": "alert",
        "event_id": event_id,
        "camera_id": camera.id,
        "camera_name": camera.name,
        "species": species,
        "confidence": confidence,
        "location_lat": location_lat,
        "location_lng": location_lng,
        "track_id": track_id,
    }


async def process_detection(
    session: AsyncSession,
    raw: DetectionPayload,
) -> dict[str, Any]:
    species_norm = raw.species.strip().lower()
    await stream_tracks.upsert_track(
        raw.track_id,
        species_norm,
        raw.location_lat,
        raw.location_lng,
    )

    reasons: list[str] = []
    if species_norm not in {s.lower() for s in settings.INTRUSION_SPECIES}:
        reasons.append("species_not_in_intrusion_list")
        return {"persisted": False, "reasons": reasons}

    if raw.confidence < settings.MIN_CONFIDENCE:
        reasons.append("below_min_confidence")
        return {"persisted": False, "reasons": reasons}

    cam_result = await session.execute(
        select(Camera).where(Camera.id == raw.camera_id)
    )
    camera = cam_result.scalar_one_or_none()
    if camera is None:
        reasons.append("camera_not_found")
        return {"persisted": False, "reasons": reasons}

    if camera.zone_polygon:
        if not _point_in_polygon(
            raw.location_lat,
            raw.location_lng,
            camera.zone_polygon,
        ):
            reasons.append("outside_zone_polygon")
            return {"persisted": False, "reasons": reasons}

    if _is_duplicate(species_norm, raw.location_lat, raw.location_lng):
        reasons.append("dedup_cooldown_or_proximity")
        return {"persisted": False, "reasons": reasons}

    event = Event(
        camera_id=camera.id,
        species=species_norm,
        confidence=raw.confidence,
        location_lat=raw.location_lat,
        location_lng=raw.location_lng,
        track_id=raw.track_id,
        bounding_box=raw.bounding_box,
        frame_timestamp=raw.frame_timestamp,
    )
    session.add(event)
    await session.flush()

    payload = build_alert_payload(
        event.id,
        camera,
        species_norm,
        raw.confidence,
        raw.location_lat,
        raw.location_lng,
        raw.track_id,
    )

    alert = Alert(event_id=event.id, acknowledged=False, payload_json=payload)
    session.add(alert)
    await session.flush()
    payload["alert_id"] = alert.id

    _record_fire(species_norm, raw.location_lat, raw.location_lng, raw.confidence)

    await manager.broadcast(payload)

    send_webhook_notification.delay(payload)
    send_email_notification.delay(payload)
    send_sms_notification.delay(payload)

    return {
        "persisted": True,
        "event_id": event.id,
        "alert_id": alert.id,
        "reasons": reasons,
    }
