from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import Camera, Event
from schemas import CameraCreate, CameraOut, CameraUpdate

router = APIRouter(prefix="/cameras", tags=["cameras"])


async def _last_event_for_camera(
    session: AsyncSession, camera_id: int
) -> tuple[str | None, datetime | None]:
    q = await session.execute(
        select(Event)
        .where(Event.camera_id == camera_id)
        .order_by(Event.created_at.desc())
        .limit(1)
    )
    ev = q.scalar_one_or_none()
    if ev is None:
        return None, None
    return ev.species, ev.created_at


@router.get("", response_model=list[CameraOut])
async def list_cameras(session: AsyncSession = Depends(get_db)) -> list[CameraOut]:
    result = await session.execute(select(Camera).order_by(Camera.id))
    cams = result.scalars().all()
    out: list[CameraOut] = []
    for c in cams:
        sp, at = await _last_event_for_camera(session, c.id)
        out.append(
            CameraOut(
                id=c.id,
                name=c.name,
                location_lat=c.location_lat,
                location_lng=c.location_lng,
                stream_url=c.stream_url,
                zone_polygon=c.zone_polygon,
                last_event_species=sp,
                last_event_at=at,
            )
        )
    return out


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
async def create_camera(
    body: CameraCreate,
    session: AsyncSession = Depends(get_db),
) -> CameraOut:
    cam = Camera(
        name=body.name,
        location_lat=body.location_lat,
        location_lng=body.location_lng,
        stream_url=body.stream_url,
        zone_polygon=body.zone_polygon,
    )
    session.add(cam)
    await session.flush()
    await session.commit()
    await session.refresh(cam)
    return CameraOut(
        id=cam.id,
        name=cam.name,
        location_lat=cam.location_lat,
        location_lng=cam.location_lng,
        stream_url=cam.stream_url,
        zone_polygon=cam.zone_polygon,
        last_event_species=None,
        last_event_at=None,
    )


@router.get("/{camera_id}", response_model=CameraOut)
async def get_camera(
    camera_id: int,
    session: AsyncSession = Depends(get_db),
) -> CameraOut:
    cam = await session.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    sp, at = await _last_event_for_camera(session, cam.id)
    return CameraOut(
        id=cam.id,
        name=cam.name,
        location_lat=cam.location_lat,
        location_lng=cam.location_lng,
        stream_url=cam.stream_url,
        zone_polygon=cam.zone_polygon,
        last_event_species=sp,
        last_event_at=at,
    )


@router.put("/{camera_id}", response_model=CameraOut)
async def update_camera(
    camera_id: int,
    body: CameraUpdate,
    session: AsyncSession = Depends(get_db),
) -> CameraOut:
    cam = await session.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(cam, k, v)
    await session.commit()
    await session.refresh(cam)
    sp, at = await _last_event_for_camera(session, cam.id)
    return CameraOut(
        id=cam.id,
        name=cam.name,
        location_lat=cam.location_lat,
        location_lng=cam.location_lng,
        stream_url=cam.stream_url,
        zone_polygon=cam.zone_polygon,
        last_event_species=sp,
        last_event_at=at,
    )


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_camera(
    camera_id: int,
    session: AsyncSession = Depends(get_db),
) -> None:
    cam = await session.get(Camera, camera_id)
    if cam is None:
        raise HTTPException(status_code=404, detail="Camera not found")
    session.delete(cam)
    await session.commit()
