import asyncio
import time
from typing import Any

_lock = asyncio.Lock()
_tracks: dict[str, dict[str, Any]] = {}
_TRACK_TTL_SECONDS = 60.0


async def upsert_track(
    track_id: str | None,
    species: str,
    location_lat: float,
    location_lng: float,
) -> None:
    key = track_id or f"anon_{time.monotonic_ns()}"
    async with _lock:
        _tracks[key] = {
            "track_id": key,
            "species": species,
            "location_lat": location_lat,
            "location_lng": location_lng,
            "last_seen_monotonic": time.monotonic(),
        }


async def get_active_tracks() -> list[dict[str, Any]]:
    now = time.monotonic()
    async with _lock:
        stale = [
            k
            for k, v in _tracks.items()
            if now - float(v["last_seen_monotonic"]) > _TRACK_TTL_SECONDS
        ]
        for k in stale:
            del _tracks[k]
        return [
            {
                "track_id": v["track_id"],
                "species": v["species"],
                "location_lat": v["location_lat"],
                "location_lng": v["location_lng"],
            }
            for v in _tracks.values()
        ]
