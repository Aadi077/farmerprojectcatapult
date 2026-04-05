from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class CameraCreate(BaseModel):
    name: str
    location_lat: float
    location_lng: float
    stream_url: str | None = None
    zone_polygon: list[dict[str, float]] | None = None


class CameraUpdate(BaseModel):
    name: str | None = None
    location_lat: float | None = None
    location_lng: float | None = None
    stream_url: str | None = None
    zone_polygon: list[dict[str, float]] | None = None


class CameraOut(BaseModel):
    id: int
    name: str
    location_lat: float
    location_lng: float
    stream_url: str | None
    zone_polygon: list[dict[str, float]] | None
    last_event_species: str | None = None
    last_event_at: datetime | None = None

    model_config = {"from_attributes": True}


class DetectionIn(BaseModel):
    camera_id: int
    species: str
    confidence: float
    location_lat: float
    location_lng: float
    track_id: str | None = None
    frame_timestamp: str | None = None
    bounding_box: list[float] | None = None


class EventOut(BaseModel):
    id: int
    camera_id: int
    camera_name: str
    species: str
    confidence: float
    location_lat: float
    location_lng: float
    track_id: str | None
    created_at: datetime
    alert_acknowledged: bool

    model_config = {"from_attributes": False}


class AlertOut(BaseModel):
    id: int
    event_id: int
    acknowledged: bool
    created_at: datetime
    payload_json: dict[str, Any] | None

    model_config = {"from_attributes": True}


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
