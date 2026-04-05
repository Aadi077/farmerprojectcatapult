from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from database import get_db
from models import Event
from schemas import DetectionIn, EventOut
from services.detection_pipeline import DetectionPayload, process_detection

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[EventOut])
async def list_events(
    session: AsyncSession = Depends(get_db),
    camera_id: int | None = None,
    species: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> list[EventOut]:
    stmt = select(Event).options(
        selectinload(Event.camera),
        selectinload(Event.alerts),
    )
    if camera_id is not None:
        stmt = stmt.where(Event.camera_id == camera_id)
    if species:
        stmt = stmt.where(Event.species == species.strip().lower())
    if start is not None:
        stmt = stmt.where(Event.created_at >= start)
    if end is not None:
        stmt = stmt.where(Event.created_at <= end)
    stmt = stmt.order_by(Event.created_at.desc()).offset(skip).limit(limit)
    result = await session.execute(stmt)
    events = result.scalars().unique().all()
    out: list[EventOut] = []
    for ev in events:
        cam_name = ev.camera.name if ev.camera else ""
        if ev.alerts:
            ack_bool = all(a.acknowledged for a in ev.alerts)
        else:
            ack_bool = True
        out.append(
            EventOut(
                id=ev.id,
                camera_id=ev.camera_id,
                camera_name=cam_name,
                species=ev.species,
                confidence=ev.confidence,
                location_lat=ev.location_lat,
                location_lng=ev.location_lng,
                track_id=ev.track_id,
                created_at=ev.created_at,
                alert_acknowledged=ack_bool,
            )
        )
    return out


@router.post("/process")
async def events_process(
    body: DetectionIn,
    session: AsyncSession = Depends(get_db),
) -> dict:
    payload = DetectionPayload(
        camera_id=body.camera_id,
        species=body.species,
        confidence=body.confidence,
        location_lat=body.location_lat,
        location_lng=body.location_lng,
        track_id=body.track_id,
        frame_timestamp=body.frame_timestamp,
        bounding_box=body.bounding_box,
    )
    result = await process_detection(session, payload)
    await session.commit()
    return result
