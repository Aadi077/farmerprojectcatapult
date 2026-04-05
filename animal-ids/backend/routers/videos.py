from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from services.video_detection import VideoAnalysisError, analyze_video_bytes, check_analysis_ready

router = APIRouter(prefix="/videos", tags=["videos"])


@router.get("/analyze/ready")
async def analyze_ready() -> dict:
    ready, missing = check_analysis_ready()
    return {"ready": ready, "missing": missing}


@router.post("/analyze")
async def analyze_video(file: UploadFile = File(...)) -> dict:
    if not file.filename:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_upload", "detail": "Missing filename."},
        )
    suffix = ".mp4"
    lower = file.filename.lower()
    for ext in (".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"):
        if lower.endswith(ext):
            suffix = ext
            break
    try:
        content = await file.read()
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={"error": "read_failed", "detail": str(e)},
        )
    if not content:
        return JSONResponse(
            status_code=400,
            content={"error": "empty_file", "detail": "Uploaded file is empty."},
        )
    try:
        return analyze_video_bytes(content, suffix=suffix)
    except VideoAnalysisError as e:
        return JSONResponse(
            status_code=e.status_code,
            content={"error": e.code, "detail": e.detail},
        )
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={
                "error": "video_analysis_failed",
                "detail": str(e),
            },
        )
