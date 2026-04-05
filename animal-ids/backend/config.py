import json
import re
from functools import lru_cache
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "sqlite+aiosqlite:///./animal_ids.db"

    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )
    CORS_ORIGIN_REGEX: str = (
        r"http://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+)(:\d+)?"
    )

    YOLO_WEIGHTS: str = "yolov8n.pt"
    VIDEO_MIN_CONFIDENCE: float = 0.25
    VIDEO_FRAME_STRIDE: int = 10
    VIDEO_MAX_FRAMES_SAMPLE: int = 200
    VIDEO_MAX_SCAN_SECONDS: float = 120.0
    VIDEO_MAX_FRAMES_READ: int = 3000
    VIDEO_YOLO_DEVICE: str = "cpu"
    VIDEO_YOLO_IMGSZ: int = 640
    VIDEO_DEBUG: bool = False
    VIDEO_YOLO_ALLOW_ALL_CLASSES: bool = False

    INTRUSION_SPECIES: list[str] = Field(
        default_factory=lambda: [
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
    )
    MIN_CONFIDENCE: float = 0.3
    DEDUP_DISTANCE_METERS: float = 10.0
    DEDUP_COOLDOWN_SECONDS: int = 30

    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_TASK_ALWAYS_EAGER: bool = True

    WEBHOOK_URL: str | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    ALERT_EMAIL_TO: str | None = None
    TWILIO_ACCOUNT_SID: str | None = None
    TWILIO_AUTH_TOKEN: str | None = None
    TWILIO_FROM_NUMBER: str | None = None
    ALERT_SMS_TO: str | None = None

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Any) -> list[str]:
        if v is None:
            return [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            ]
        if isinstance(v, list):
            return [str(x) for x in v]
        if isinstance(v, str):
            s = v.strip()
            if s.startswith("["):
                try:
                    parsed = json.loads(s)
                    if isinstance(parsed, list):
                        return [str(x) for x in parsed]
                except json.JSONDecodeError:
                    pass
            return [part.strip() for part in s.split(",") if part.strip()]
        return [str(v)]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def cors_origin_regex_compiled() -> re.Pattern[str] | None:
    try:
        return re.compile(settings.CORS_ORIGIN_REGEX)
    except re.error:
        return None
