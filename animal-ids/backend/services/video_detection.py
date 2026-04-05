from __future__ import annotations

import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Any

from config import settings

logger = logging.getLogger(__name__)

COCO_ANIMAL_CLASSES: frozenset[str] = frozenset(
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

_model_cache: Any = None


def check_analysis_ready() -> tuple[bool, list[str]]:
    missing: list[str] = []
    try:
        import cv2  # noqa: F401
    except Exception as e:
        missing.append(f"opencv: {e!s}")
    try:
        import ultralytics  # noqa: F401
    except Exception as e:
        missing.append(f"ultralytics: {e!s}")
    return (len(missing) == 0, missing)


def _get_model() -> Any:
    global _model_cache
    if _model_cache is None:
        from ultralytics import YOLO

        _model_cache = YOLO(settings.YOLO_WEIGHTS)
    return _model_cache


@dataclass
class VideoAnalysisError(Exception):
    code: str
    detail: str
    status_code: int = 400


def analyze_video_bytes(content: bytes, suffix: str = ".mp4") -> dict[str, Any]:
    ready, missing = check_analysis_ready()
    if not ready:
        raise VideoAnalysisError(
            code="opencv or ultralytics not installed",
            detail="; ".join(missing),
            status_code=503,
        )

    import cv2

    tmp_path: str | None = None
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=suffix)
        os.close(fd)
        with open(tmp_path, "wb") as f:
            f.write(content)
        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise VideoAnalysisError(
                code="video_unreadable",
                detail="Could not open video file for reading.",
                status_code=400,
            )

        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0) or 30.0
        frame_count_est = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        duration = frame_count_est / fps if fps > 0 else 0.0

        model = _get_model()
        stride = max(1, int(settings.VIDEO_FRAME_STRIDE))
        max_read = int(settings.VIDEO_MAX_FRAMES_READ)
        max_sample = int(settings.VIDEO_MAX_FRAMES_SAMPLE)
        max_seconds = float(settings.VIDEO_MAX_SCAN_SECONDS)
        min_conf = float(settings.VIDEO_MIN_CONFIDENCE)
        device = settings.VIDEO_YOLO_DEVICE
        imgsz = int(settings.VIDEO_YOLO_IMGSZ)
        allow_all = bool(settings.VIDEO_YOLO_ALLOW_ALL_CLASSES)

        animals: list[dict[str, Any]] = []
        warnings: list[str] = []
        total_frames_scanned = 0
        frames_read = 0
        frame_index = 0
        any_detection_non_animal = False
        any_detection_filtered = False

        warnings.append(
            f"Frame stride {stride}: only every {stride}th frame is considered for sampling."
        )
        warnings.append(
            f"At most {max_sample} frames will be analyzed with YOLO; "
            f"at most {max_read} frames will be read from the file."
        )
        warnings.append(
            f"Scan stops after {max_seconds}s of video time (by frame timestamps)."
        )
        if not allow_all:
            warnings.append(
                "Results filter to COCO animal classes unless VIDEO_YOLO_ALLOW_ALL_CLASSES=true."
            )

        while frames_read < max_read and total_frames_scanned < max_sample:
            ok, frame = cap.read()
            if not ok:
                break
            t_sec = frame_index / fps if fps > 0 else 0.0
            if t_sec > max_seconds:
                warnings.append(
                    f"Scan capped at {max_seconds}s of video content (VIDEO_MAX_SCAN_SECONDS)."
                )
                break

            frames_read += 1
            if frame_index % stride != 0:
                frame_index += 1
                continue

            results = model.predict(
                source=frame,
                conf=min_conf,
                device=device,
                imgsz=imgsz,
                verbose=False,
            )
            total_frames_scanned += 1
            if not results:
                frame_index += 1
                continue
            r0 = results[0]
            if r0.boxes is None or len(r0.boxes) == 0:
                frame_index += 1
                continue

            names = r0.names or {}
            for box in r0.boxes:
                cls_id = int(box.cls[0].item()) if box.cls is not None else -1
                conf = float(box.conf[0].item()) if box.conf is not None else 0.0
                raw_name = str(names.get(cls_id, str(cls_id))).lower()
                xyxy = box.xyxy[0].cpu().numpy().tolist()
                if len(xyxy) >= 4:
                    bbox = [float(xyxy[0]), float(xyxy[1]), float(xyxy[2]), float(xyxy[3])]
                else:
                    bbox = [0.0, 0.0, 0.0, 0.0]

                if raw_name not in COCO_ANIMAL_CLASSES:
                    any_detection_non_animal = True
                if not allow_all and raw_name not in COCO_ANIMAL_CLASSES:
                    any_detection_filtered = True
                    continue

                animals.append(
                    {
                        "species": raw_name,
                        "confidence": conf,
                        "frame_index": frame_index,
                        "timestamp_seconds": round(t_sec, 3),
                        "raw_class_name": raw_name,
                        "bounding_box": bbox,
                    }
                )

            frame_index += 1

        cap.release()

        if not animals:
            if any_detection_filtered or any_detection_non_animal:
                warnings.append(
                    "No COCO animal classes detected — consider enabling "
                    "VIDEO_YOLO_ALLOW_ALL_CLASSES or using custom YOLO weights "
                    "trained for your species."
                )
            else:
                warnings.append(
                    "No animals detected in analyzed frames — try lowering "
                    "VIDEO_MIN_CONFIDENCE or using a clearer video."
                )

        if frame_count_est == 0 and duration == 0:
            duration = frame_index / fps if fps > 0 else 0.0

        return {
            "animals": animals,
            "total_frames_scanned": total_frames_scanned,
            "video_duration_seconds": round(
                duration if duration > 0 else (frame_index / fps if fps > 0 else 0.0),
                3,
            ),
            "model_weights": settings.YOLO_WEIGHTS,
            "warnings": warnings,
        }
    finally:
        if tmp_path and os.path.isfile(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                logger.debug("temp video cleanup failed: %s", tmp_path)
