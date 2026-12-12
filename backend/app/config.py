"""Application configuration using Pydantic BaseSettings."""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings for AI Humanoid Robot V2 Server."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Core application
    ENVIRONMENT: str = "development"
    APP_NAME: str = "AI Humanoid Robot V2 Server"
    APP_VERSION: str = "2.0.0"
    LOG_LEVEL: str = "INFO"

    # Google Gemini
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # Database
    DATABASE_URL: str = "sqlite:///./robot_v2.db"

    # Security & Authentication
    DEVICE_AUTH_SECRET: str = "dev-insecure-secret-change-in-production"
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "robot-admin-2026"
    DASHBOARD_API_KEY: str = ""
    AUTH_TOKEN_EXPIRE_HOURS: int = 24

    # CORS
    FRONTEND_URL: str = "http://localhost:5173"

    # STT Configuration
    STT_PROVIDER: str = "auto"  # auto | gemini | google_cloud | speech_recognition
    GOOGLE_STT_API_KEY: str = ""

    # TTS Configuration
    TTS_PROVIDER: str = "edge"
    TTS_VOICE_EN: str = "en-US-AriaNeural"
    TTS_VOICE_HI: str = "hi-IN-SwaraNeural"
    TTS_SPEAKING_RATE: str = "+0%"
    TTS_OUTPUT_SAMPLE_RATE: int = 16000

    # Ephemeral Audio Storage
    AUDIO_TEMP_DIR: str = "./tmp_audio"
    AUDIO_RETENTION_ENABLED: bool = True
    AUDIO_RETENTION_SECONDS: int = 900

    # Robot Personality & Conversation
    ROBOT_SYSTEM_PROMPT: str = (
        "You are Aura, an intelligent, warm, and helpful humanoid robot assistant. "
        "Keep spoken answers concise, natural, and conversational (1-3 sentences unless asked for detail). "
        "Respond in the same language the user spoke (English or Hindi). "
        "Avoid markdown formatting, asterisks, or emojis in your spoken response."
    )
    CONVERSATION_HISTORY_LIMIT: int = 12

    # Rate Limiting
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 120

    # WebSocket Audio Streaming & Uploads
    WS_AUDIO_CHUNK_SIZE: int = 2048  # bytes per downlink binary PCM chunk
    WS_DOWNLINK_PACING_SEC: float = 0.04  # pace downlink slightly faster than real-time to protect ESP32 SRAM
    WS_MAX_AUDIO_DURATION_SEC: int = 30
    WS_HEARTBEAT_TIMEOUT_SEC: int = 90
    MAX_AUDIO_UPLOAD_BYTES: int = 10 * 1024 * 1024  # 10 MB max upload

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        """Convert Render's postgres:// or postgresql:// URL to postgresql+psycopg://."""
        if not v:
            return "sqlite:///./robot_v2.db"
        if v.startswith("postgres://"):
            return v.replace("postgres://", "postgresql+psycopg://", 1)
        if v.startswith("postgresql://") and "+psycopg" not in v:
            return v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v

    @property
    def cors_origins(self) -> List[str]:
        """Parse comma-separated FRONTEND_URL values into clean origin list."""
        origins = [o.strip().rstrip("/") for o in self.FRONTEND_URL.split(",") if o.strip()]
        if self.ENVIRONMENT == "development":
            for dev_origin in ("http://localhost:5173", "http://127.0.0.1:5173"):
                if dev_origin not in origins:
                    origins.append(dev_origin)
        return origins

    @property
    def audio_dir_path(self) -> Path:
        """Resolved path to the temporary audio directory."""
        path = Path(self.AUDIO_TEMP_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
