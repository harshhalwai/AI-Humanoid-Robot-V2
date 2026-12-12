"""Message ORM model storing user transcripts and AI responses."""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Message(Base):
    """Individual utterance or AI reply inside a conversation."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False)
    device_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    sender: Mapped[str] = mapped_column(String(16), nullable=False)  # USER | AI
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(32), default="COMPLETED", nullable=False)
    processing_duration: Mapped[float | None] = mapped_column(Float, nullable=True)
    audio_status: Mapped[str] = mapped_column(String(32), default="NONE", nullable=False)
    response_id: Mapped[str | None] = mapped_column(String(128), unique=True, index=True, nullable=True)

    conversation = relationship("Conversation", back_populates="messages")
