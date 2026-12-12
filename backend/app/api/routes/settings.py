"""Runtime server & robot personality settings routes (never exposes secrets)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.logging import create_system_log
from app.core.websocket_manager import ws_manager
from app.database import get_db
from app.dependencies import require_dashboard_auth
from app.schemas.conversation import SettingsPayload, SettingsResponse
from app.services.gemini_service import gemini_service
from app.services.settings_service import get_runtime_settings, update_runtime_settings
from app.services.stt_service import stt_service

router = APIRouter(prefix="/api/settings", tags=["Settings"])


@router.get("", response_model=SettingsResponse)
def read_settings(
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> SettingsResponse:
    """Return active non-secret robot & pipeline configuration."""
    env = get_settings()
    runtime = get_runtime_settings(db)
    return SettingsResponse(
        **runtime.model_dump(),
        gemini_model=env.GEMINI_MODEL,
        gemini_configured=bool(env.GEMINI_API_KEY),
        stt_providers_available=stt_service.get_available_providers(),
        tts_output_sample_rate=env.TTS_OUTPUT_SAMPLE_RATE,
        extra_info={
            "ws_audio_chunk_size": env.WS_AUDIO_CHUNK_SIZE,
            "max_audio_duration_sec": env.WS_MAX_AUDIO_DURATION_SEC,
        },
    )


@router.put("", response_model=SettingsResponse)
async def save_settings(
    payload: SettingsPayload,
    db: Session = Depends(get_db),
    user: str = Depends(require_dashboard_auth),
) -> SettingsResponse:
    """Update runtime robot personality, STT/TTS voices, and retention settings."""
    env = get_settings()
    updated = update_runtime_settings(db, payload)
    log_entry = create_system_log(
        db=db,
        log_level="INFO",
        event_type="SYSTEM",
        message=f"Server settings updated by {user}.",
    )
    await ws_manager.broadcast_dashboard(
        event="SETTINGS_UPDATED",
        data={
            "operating_mode": updated.operating_mode,
            "log": {
                "id": log_entry.id,
                "device_id": None,
                "log_level": log_entry.log_level,
                "event_type": log_entry.event_type,
                "message": log_entry.message,
                "timestamp": log_entry.timestamp.isoformat(),
            },
        },
    )
    return SettingsResponse(
        **updated.model_dump(),
        gemini_model=env.GEMINI_MODEL,
        gemini_configured=bool(env.GEMINI_API_KEY),
        stt_providers_available=stt_service.get_available_providers(),
        tts_output_sample_rate=env.TTS_OUTPUT_SAMPLE_RATE,
        extra_info={
            "ws_audio_chunk_size": env.WS_AUDIO_CHUNK_SIZE,
            "max_audio_duration_sec": env.WS_MAX_AUDIO_DURATION_SEC,
        },
    )


@router.post("/test-gemini")
async def test_gemini_connection(
    _: str = Depends(require_dashboard_auth),
) -> dict[str, str | bool]:
    """Verify live Gemini API connectivity without exposing the API key."""
    return await gemini_service.test_connection()
