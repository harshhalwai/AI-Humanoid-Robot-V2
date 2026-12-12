"""Audio upload, inspection, and ephemeral audio retrieval routes."""

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import verify_dashboard_credentials
from app.database import get_db
from app.dependencies import authenticate_device, extract_bearer, rate_limit_guard, require_dashboard_auth
from app.models.audio import AudioRecord
from app.schemas.conversation import AudioRecordResponse, AudioUploadResponse
from app.services.audio_service import audio_service
from app.services.conversation_service import process_voice_audio
from app.services.gemini_service import GeminiUpstreamError

router = APIRouter(prefix="/api/audio", tags=["Audio"])
SUPPORTED_AUDIO_FORMATS = {"wav", "pcm", "pcm_s16le", "mp3", "ogg", "webm"}


def _to_audio_response(rec: AudioRecord) -> AudioRecordResponse:
    has_file = bool(rec.storage_reference and Path(rec.storage_reference).exists())
    data = AudioRecordResponse.model_validate(rec)
    data.has_file = has_file
    return data


@router.get("", response_model=list[AudioRecordResponse])
def list_audio_records(
    device_id: Optional[str] = Query(default=None),
    audio_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> list[AudioRecordResponse]:
    """List recent incoming and outgoing audio processing records."""
    query = db.query(AudioRecord)
    if device_id:
        query = query.filter(AudioRecord.device_id == device_id)
    if audio_type:
        query = query.filter(AudioRecord.audio_type == audio_type)
    rows = query.order_by(AudioRecord.created_at.desc()).limit(limit).all()
    return [_to_audio_response(r) for r in rows]


@router.post("/upload", response_model=AudioUploadResponse, dependencies=[Depends(rate_limit_guard)])
async def upload_audio(
    device_id: str = Form(...),
    session_id: str = Form(default="http-upload-session"),
    audio_format: str = Form(default="wav"),
    sample_rate: int = Form(default=16000),
    channels: int = Form(default=1),
    file: bytes = File(...),
    authorization: Optional[str] = Header(default=None),
    x_device_token: Optional[str] = Header(default=None),
    x_dashboard_key: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> AudioUploadResponse:
    """HTTP audio upload fallback/test endpoint processing STT -> Gemini -> TTS."""
    settings = get_settings()
    bearer = extract_bearer(authorization)
    is_dashboard = verify_dashboard_credentials(bearer, x_dashboard_key) is not None
    if not is_dashboard:
        authenticate_device(device_id=device_id, db=db, raw_token=x_device_token or bearer)

    if not file:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded audio file is empty")
    if len(file) > settings.MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Audio upload exceeds maximum allowed size of {settings.MAX_AUDIO_UPLOAD_BYTES} bytes.",
        )
    if audio_format.lower() not in SUPPORTED_AUDIO_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format '{audio_format}'. Supported: {sorted(SUPPORTED_AUDIO_FORMATS)}",
        )

    try:
        result = await process_voice_audio(
            db=db,
            device_id=device_id,
            session_id=session_id,
            audio_bytes=file,
            audio_format=audio_format,
            sample_rate=sample_rate,
            channels=channels,
            stream_to_ws=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    return AudioUploadResponse(
        audio_id=result.output_audio_id,
        conversation_id=result.conversation_id,
        session_id=result.session_id,
        response_id=result.response_id,
        recognized_text=result.user_message.message_text,
        language=result.user_message.language,
        ai_response_text=result.ai_message.message_text,
        audio_status=result.audio_status,
        output_audio_id=result.output_audio_id,
        processing_duration_sec=result.total_duration_sec,
    )


@router.get("/{audio_id}", response_model=AudioRecordResponse)
def get_audio_metadata(
    audio_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> AudioRecordResponse:
    """Retrieve metadata for an audio record."""
    rec = db.query(AudioRecord).filter(AudioRecord.audio_id == audio_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio record not found")
    return _to_audio_response(rec)


@router.get("/{audio_id}/download")
def download_audio(
    audio_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> Response:
    """Download temporary WAV audio clip if still retained on ephemeral disk."""
    rec = db.query(AudioRecord).filter(AudioRecord.audio_id == audio_id).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio record not found")
    data = audio_service.read_audio_file(rec)
    if data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Audio file has expired or retention is disabled.",
        )
    return Response(content=data, media_type="audio/wav")
