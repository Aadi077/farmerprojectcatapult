from fastapi import APIRouter

from services import stream_tracks

router = APIRouter(prefix="/stream", tags=["stream"])


@router.get("/tracks")
async def get_tracks() -> dict:
    tracks = await stream_tracks.get_active_tracks()
    return {"tracks": tracks}
