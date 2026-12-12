"""AudioRecord ORM model tracking ephemeral incoming and outgoing audio."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AudioRecord(Base):
    """Metadata and temporary storage reference for voice audio clips."""

    __tablename__ = "audio_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    audio_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    device_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    conversation_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    response_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    audio_type: Mapped[str] = mapped_column(String(32), nullable=False)  # USER_INPUT | AI_RESPONSE
    audio_format: Mapped[str] = mapped_column(String(32), nullable=False)  # pcm_s16le | wav | mp3
    sample_rate: Mapped[int] = mapped_column(Integer, default=16000, nullable=False)
    channels: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    byte_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)
    processing_status: Mapped[str] = mapped_column(String(32), default="RECEIVED", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
