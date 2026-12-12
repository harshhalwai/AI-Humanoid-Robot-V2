"""Ephemeral audio storage, retention lifecycle, and cleanup service."""

import logging
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.audio import AudioRecord

logger = logging.getLogger("ai_robot_v2.audio")


class AudioService:
    """Handles temporary storage and automatic cleanup for Render's ephemeral disk."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def save_audio_record(
        self,
        db: Session,
        device_id: str,
        audio_bytes: bytes,
        audio_type: str,
        audio_format: str,
        sample_rate: int = 16000,
        channels: int = 1,
        duration: float = 0.0,
        conversation_id: Optional[int] = None,
        response_id: Optional[str] = None,
        processing_status: str = "RECEIVED",
        retention_enabled: Optional[bool] = None,
        retention_seconds: Optional[int] = None,
        extension: str = "wav",
    ) -> AudioRecord:
        audio_id = str(uuid.uuid4())
        retain = self.settings.AUDIO_RETENTION_ENABLED if retention_enabled is None else retention_enabled
        ttl = self.settings.AUDIO_RETENTION_SECONDS if retention_seconds is None else retention_seconds

        storage_ref: Optional[str] = None
        expires_at: Optional[datetime] = None
        now = datetime.now(timezone.utc)

        if retain and audio_bytes:
            file_path = self.settings.audio_dir_path / f"{audio_id}.{extension.lstrip('.')}"
            file_path.write_bytes(audio_bytes)
            storage_ref = str(file_path.resolve())
            expires_at = now + timedelta(seconds=ttl)

        record = AudioRecord(
            audio_id=audio_id,
            device_id=device_id,
            conversation_id=conversation_id,
            response_id=response_id,
            audio_type=audio_type,
            audio_format=audio_format,
            sample_rate=sample_rate,
            channels=channels,
            duration=duration,
            byte_size=len(audio_bytes),
            storage_reference=storage_ref,
            processing_status=processing_status,
            created_at=now,
            expires_at=expires_at,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    def update_status(
        self,
        db: Session,
        audio_id: Optional[str] = None,
        response_id: Optional[str] = None,
        status: str = "PLAYED",
    ) -> None:
        query = db.query(AudioRecord)
        if audio_id:
            rec = query.filter(AudioRecord.audio_id == audio_id).first()
        elif response_id:
            rec = query.filter(AudioRecord.response_id == response_id).order_by(AudioRecord.id.desc()).first()
        else:
            return
        if rec:
            rec.processing_status = status
            db.commit()

    def read_audio_file(self, record: AudioRecord) -> Optional[bytes]:
        if not record.storage_reference:
            return None
        path = Path(record.storage_reference)
        if not path.exists():
            return None
        return path.read_bytes()

    def cleanup_expired_audio(self, db: Session) -> int:
        """Delete expired temporary audio files and mark records EXPIRED."""
        now = datetime.now(timezone.utc)
        expired_records = (
            db.query(AudioRecord)
            .filter(
                AudioRecord.expires_at.isnot(None),
                AudioRecord.expires_at < now,
                AudioRecord.storage_reference.isnot(None),
            )
            .all()
        )
        removed = 0
        for rec in expired_records:
            if rec.storage_reference:
                try:
                    if os.path.exists(rec.storage_reference):
                        os.remove(rec.storage_reference)
                    removed += 1
                except OSError as exc:
                    logger.warning("Failed removing expired audio %s: %s", rec.storage_reference, exc)
                rec.storage_reference = None
                if rec.processing_status not in ("PLAYED", "FAILED"):
                    rec.processing_status = "EXPIRED"
        if expired_records:
            db.commit()
        return removed


audio_service = AudioService()
