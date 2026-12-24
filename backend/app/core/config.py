from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    APP_NAME: str = "PAANI ALERT"
    APP_VERSION: str = "1.0.0"

    SECRET_KEY: str = "dev-only-insecure-key-change-in-production-paani-alert-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'paani_alert.db').as_posix()}"

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash"
    GEMINI_FALLBACK_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: int = 30
    GEMINI_MAX_503_RETRIES: int = 2

    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_TIMEOUT_SECONDS: int = 20

    ALLOWED_ORIGINS: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:8000,http://127.0.0.1:8000,"
        "http://localhost:3000"
    )

    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")
    MAX_UPLOAD_MB: int = 8
    MAX_IMAGES_PER_REPORT: int = 5
    MAX_VIDEO_MB: int = 35
    MAX_VIDEOS_PER_REPORT: int = 1
    MAX_VIDEO_DURATION_SECONDS: int = 90
    VIDEO_FRAMES_TO_ANALYZE: int = 4
    RATE_LIMIT_ENABLED: bool = True

    # Configurable Geocoding Provider (OpenStreetMap Nominatim by default)
    GEOCODING_PROVIDER: str = "nominatim"
    GEOCODING_BASE_URL: str = "https://nominatim.openstreetmap.org"
    GEOCODING_USER_AGENT: str = "PAANI-ALERT-Karachi-Civic-App/1.0 (CodeStorm Hackathon)"
    GEOCODING_TIMEOUT_SECONDS: float = 5.0

    SEED_DEMO_DATA: bool = True
    DEMO_ADMIN_EMAIL: str = "admin@paanialert.pk"
    DEMO_ADMIN_PASSWORD: str = "AdminPaani2026!"
    DEMO_CITIZEN_EMAIL: str = "citizen@paanialert.pk"
    DEMO_CITIZEN_PASSWORD: str = "CitizenPaani2026!"

    PUBLIC_LOCATION_ROUND_DECIMALS: int = Field(default=4, ge=2, le=6)

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = BACKEND_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def max_video_bytes(self) -> int:
        return self.MAX_VIDEO_MB * 1024 * 1024

    @property
    def gemini_configured(self) -> bool:
        key = self.GEMINI_API_KEY.strip()
        return bool(key) and not key.startswith("your-") and len(key) > 15

    @property
    def groq_configured(self) -> bool:
        key = self.GROQ_API_KEY.strip()
        return bool(key) and not key.startswith("your-") and len(key) > 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
