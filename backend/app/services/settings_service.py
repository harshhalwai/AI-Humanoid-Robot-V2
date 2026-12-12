"""Runtime settings management persisted in PostgreSQL/SQLite."""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.system_log import SystemSetting
from app.schemas.conversation import SettingsPayload


def get_runtime_settings(db: Session) -> SettingsPayload:
    """Load effective non-secret settings (DB overrides layered over env defaults)."""
    env = get_settings()
    rows = {r.key: r.value for r in db.query(SystemSetting).all()}

    return SettingsPayload(
        robot_system_prompt=rows.get("robot_system_prompt", env.ROBOT_SYSTEM_PROMPT),
        stt_provider=rows.get("stt_provider", env.STT_PROVIDER),
        tts_provider=rows.get("tts_provider", env.TTS_PROVIDER),
        tts_voice_en=rows.get("tts_voice_en", env.TTS_VOICE_EN),
        tts_voice_hi=rows.get("tts_voice_hi", env.TTS_VOICE_HI),
        tts_speaking_rate=rows.get("tts_speaking_rate", env.TTS_SPEAKING_RATE),
        audio_retention_enabled=rows.get(
            "audio_retention_enabled", str(env.AUDIO_RETENTION_ENABLED).lower()
        ) == "true",
        audio_retention_seconds=int(
            rows.get("audio_retention_seconds", str(env.AUDIO_RETENTION_SECONDS))
        ),
        operating_mode=rows.get("operating_mode", "CONTINUOUS_HALF_DUPLEX"),
    )


def update_runtime_settings(db: Session, payload: SettingsPayload) -> SettingsPayload:
    """Persist updated runtime settings into SystemSetting table."""
    updates = {
        "robot_system_prompt": payload.robot_system_prompt,
        "stt_provider": payload.stt_provider,
        "tts_provider": payload.tts_provider,
        "tts_voice_en": payload.tts_voice_en,
        "tts_voice_hi": payload.tts_voice_hi,
        "tts_speaking_rate": payload.tts_speaking_rate,
        "audio_retention_enabled": str(payload.audio_retention_enabled).lower(),
        "audio_retention_seconds": str(payload.audio_retention_seconds),
        "operating_mode": payload.operating_mode,
    }
    now = datetime.now(timezone.utc)
    existing = {r.key: r for r in db.query(SystemSetting).all()}
    for key, val in updates.items():
        if key in existing:
            existing[key].value = val
            existing[key].updated_at = now
        else:
            db.add(SystemSetting(key=key, value=val, updated_at=now))
    db.commit()
    return get_runtime_settings(db)
