"""End-to-end voice conversation pipeline orchestration service."""

import asyncio
import logging
import math
import time
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.logging import create_system_log
from app.core.websocket_manager import ws_manager
from app.models.conversation import Conversation
from app.models.device import Device
from app.models.message import Message
from app.services.audio_service import audio_service
from app.services.gemini_service import gemini_service
from app.services.settings_service import get_runtime_settings
from app.services.stt_service import stt_service
from app.services.tts_service import tts_service
from app.utils.audio_converter import convert_audio_to_pcm16_wav
from app.utils.validators import (
    AUDIO_DIR_DOWNLINK,
    detect_text_language,
    normalize_language,
    pack_binary_audio_frame,
)

logger = logging.getLogger("ai_robot_v2.pipeline")


class ConversationPipelineResult:
    def __init__(
        self,
        conversation_id: int,
        session_id: str,
        response_id: str,
        user_message: Message,
        ai_message: Message,
        output_audio_id: str,
        audio_status: str,
        total_duration_sec: float,
    ) -> None:
        self.conversation_id = conversation_id
        self.session_id = session_id
        self.response_id = response_id
        self.user_message = user_message
        self.ai_message = ai_message
        self.output_audio_id = output_audio_id
        self.audio_status = audio_status
        self.total_duration_sec = total_duration_sec


async def _emit_log_and_event(
    db: Session,
    level: str,
    event_type: str,
    dashboard_event: str,
    message: str,
    device_id: Optional[str] = None,
    data: Optional[dict] = None,
) -> None:
    log_entry = create_system_log(
        db=db,
        log_level=level,
        event_type=event_type,
        message=message,
        device_id=device_id,
        metadata=data,
    )
    await ws_manager.broadcast_dashboard(
        event=dashboard_event,
        device_id=device_id,
        data={
            **(data or {}),
            "log": {
                "id": log_entry.id,
                "device_id": log_entry.device_id,
                "log_level": log_entry.log_level,
                "event_type": log_entry.event_type,
                "message": log_entry.message,
                "timestamp": log_entry.timestamp.isoformat(),
            },
        },
    )


def get_or_create_conversation(
    db: Session,
    device_id: str,
    session_id: Optional[str] = None,
    language: str = "en",
) -> Conversation:
    """Return active conversation for session_id or start a new one."""
    sid = session_id or f"{device_id}-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    conv = db.query(Conversation).filter(Conversation.session_id == sid).first()
    if conv:
        return conv
    conv = Conversation(
        device_id=device_id,
        session_id=sid,
        started_at=datetime.now(timezone.utc),
        language=language,
        status="ACTIVE",
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def _set_device_state(db: Session, device_id: str, state: str) -> None:
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if device:
        device.operating_state = state
        device.updated_at = datetime.now(timezone.utc)
        db.commit()


async def process_voice_audio(
    db: Session,
    device_id: str,
    session_id: str,
    audio_bytes: bytes,
    audio_format: str = "pcm_s16le",
    sample_rate: int = 16000,
    channels: int = 1,
    stream_id: Optional[str] = None,
    stream_to_ws: bool = True,
) -> ConversationPipelineResult:
    """Full pipeline: Audio -> STT -> Gemini -> TTS -> Binary WS stream to ESP32."""
    pipeline_start = time.perf_counter()
    runtime = get_runtime_settings(db)
    conv = get_or_create_conversation(db, device_id=device_id, session_id=session_id)

    _set_device_state(db, device_id, "PROCESSING")

    # Convert incoming audio to 16kHz mono WAV off the event loop
    try:
        _, wav_bytes, input_duration = await asyncio.to_thread(
            convert_audio_to_pcm16_wav,
            audio_bytes,
            audio_format,
            16000,
        )
    except Exception as exc:
        _set_device_state(db, device_id, "LISTENING")
        await _emit_log_and_event(
            db=db,
            level="ERROR",
            event_type="AUDIO",
            dashboard_event="AUDIO_INVALID",
            message=f"Corrupted or unsupported audio ({audio_format}): {exc}",
            device_id=device_id,
        )
        raise ValueError(f"Invalid or corrupted audio payload: {exc}") from exc

    in_audio_record = audio_service.save_audio_record(
        db=db,
        device_id=device_id,
        audio_bytes=wav_bytes,
        audio_type="USER_INPUT",
        audio_format=audio_format,
        sample_rate=sample_rate,
        channels=channels,
        duration=input_duration,
        conversation_id=conv.id,
        processing_status="RECEIVED",
        retention_enabled=runtime.audio_retention_enabled,
        retention_seconds=runtime.audio_retention_seconds,
        extension="wav",
    )

    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AUDIO",
        dashboard_event="VOICE_RECEIVED",
        message=f"Audio received ({len(audio_bytes)} bytes, {input_duration:.2f}s).",
        device_id=device_id,
        data={
            "audio_id": in_audio_record.audio_id,
            "conversation_id": conv.id,
            "session_id": conv.session_id,
            "duration": input_duration,
            "format": audio_format,
        },
    )

    # Step 4: Speech Recognition
    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AUDIO",
        dashboard_event="TRANSCRIPTION_STARTED",
        message="Transcription started.",
        device_id=device_id,
        data={"audio_id": in_audio_record.audio_id, "provider": runtime.stt_provider},
    )

    try:
        stt_result = await stt_service.transcribe_wav(wav_bytes, provider_override=runtime.stt_provider)
    except Exception as exc:
        _set_device_state(db, device_id, "LISTENING")
        audio_service.update_status(db, audio_id=in_audio_record.audio_id, status="FAILED")
        await _emit_log_and_event(
            db=db,
            level="ERROR",
            event_type="AUDIO",
            dashboard_event="TRANSCRIPTION_FAILED",
            message=f"Speech recognition failed: {exc}",
            device_id=device_id,
        )
        raise

    if not stt_result.text:
        _set_device_state(db, device_id, "LISTENING")
        audio_service.update_status(db, audio_id=in_audio_record.audio_id, status="TRANSCRIBED")
        await _emit_log_and_event(
            db=db,
            level="WARNING",
            event_type="AUDIO",
            dashboard_event="TRANSCRIPTION_EMPTY",
            message="No intelligible speech detected in audio clip.",
            device_id=device_id,
        )
        if stream_to_ws and ws_manager.is_device_connected(device_id):
            await ws_manager.send_json_to_device(
                device_id,
                {"type": "resume_listening", "reason": "empty_transcript"},
            )
        raise ValueError("No intelligible speech detected in audio clip.")

    audio_service.update_status(db, audio_id=in_audio_record.audio_id, status="TRANSCRIBED")

    return await _process_text_through_ai_and_tts(
        db=db,
        device_id=device_id,
        conv=conv,
        recognized_text=stt_result.text,
        language=stt_result.language,
        stt_duration=stt_result.duration_sec,
        request_id=stream_id or in_audio_record.audio_id,
        pipeline_start=pipeline_start,
        stream_to_ws=stream_to_ws,
        source_event="VOICE",
    )


async def process_text_prompt(
    db: Session,
    device_id: str,
    session_id: str,
    text: str,
    language: Optional[str] = None,
    request_id: Optional[str] = None,
    stream_to_ws: bool = True,
) -> ConversationPipelineResult:
    """Process a documented text transcript (e.g., from simulator) through Gemini + TTS."""
    pipeline_start = time.perf_counter()
    conv = get_or_create_conversation(db, device_id=device_id, session_id=session_id)
    _set_device_state(db, device_id, "PROCESSING")
    detected_lang = normalize_language(language) if language else detect_text_language(text)

    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AUDIO",
        dashboard_event="VOICE_RECEIVED",
        message=f"Simulator text prompt received ({len(text)} chars).",
        device_id=device_id,
        data={"conversation_id": conv.id, "session_id": conv.session_id, "source": "simulator_text"},
    )

    return await _process_text_through_ai_and_tts(
        db=db,
        device_id=device_id,
        conv=conv,
        recognized_text=text,
        language=detected_lang,
        stt_duration=0.0,
        request_id=request_id or str(uuid.uuid4()),
        pipeline_start=pipeline_start,
        stream_to_ws=stream_to_ws,
        source_event="TEXT",
    )


async def _process_text_through_ai_and_tts(
    db: Session,
    device_id: str,
    conv: Conversation,
    recognized_text: str,
    language: str,
    stt_duration: float,
    request_id: str,
    pipeline_start: float,
    stream_to_ws: bool,
    source_event: str,
) -> ConversationPipelineResult:
    settings = get_settings()
    runtime = get_runtime_settings(db)

    user_msg = Message(
        conversation_id=conv.id,
        device_id=device_id,
        sender="USER",
        message_text=recognized_text,
        language=language,
        timestamp=datetime.now(timezone.utc),
        processing_status="COMPLETED",
        processing_duration=stt_duration,
        audio_status="RECEIVED" if source_event == "VOICE" else "NONE",
    )
    db.add(user_msg)
    conv.language = language
    db.commit()
    db.refresh(user_msg)

    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AUDIO",
        dashboard_event="TRANSCRIPTION_COMPLETED",
        message=f"User: {recognized_text}",
        device_id=device_id,
        data={
            "message": {
                "id": user_msg.id,
                "conversation_id": conv.id,
                "device_id": device_id,
                "sender": "USER",
                "message_text": recognized_text,
                "language": language,
                "timestamp": user_msg.timestamp.isoformat(),
                "processing_status": "COMPLETED",
                "processing_duration": stt_duration,
                "audio_status": user_msg.audio_status,
            }
        },
    )

    # Step 5: Gemini AI Processing
    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AI",
        dashboard_event="AI_PROCESSING",
        message="Gemini processing started.",
        device_id=device_id,
        data={"conversation_id": conv.id, "model": settings.GEMINI_MODEL},
    )

    try:
        gemini_reply = await gemini_service.generate_reply(
            db=db,
            conversation_id=conv.id,
            user_text=recognized_text,
            language=language,
            system_prompt=runtime.robot_system_prompt,
            request_id=request_id,
            exclude_message_id=user_msg.id,
        )
    except Exception as exc:
        _set_device_state(db, device_id, "LISTENING")
        await _emit_log_and_event(
            db=db,
            level="ERROR",
            event_type="AI",
            dashboard_event="AI_FAILED",
            message=f"Gemini processing error: {exc}",
            device_id=device_id,
        )
        raise

    response_id = f"resp_{uuid.uuid4().hex[:16]}"
    ai_msg = Message(
        conversation_id=conv.id,
        device_id=device_id,
        sender="AI",
        message_text=gemini_reply.text,
        language=gemini_reply.language,
        timestamp=datetime.now(timezone.utc),
        processing_status="COMPLETED",
        processing_duration=gemini_reply.duration_sec,
        audio_status="PENDING",
        response_id=response_id,
    )
    db.add(ai_msg)
    db.commit()
    db.refresh(ai_msg)

    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AI",
        dashboard_event="AI_RESPONSE_GENERATED",
        message=f"AI: {gemini_reply.text}",
        device_id=device_id,
        data={
            "response_id": response_id,
            "message": {
                "id": ai_msg.id,
                "conversation_id": conv.id,
                "device_id": device_id,
                "sender": "AI",
                "message_text": gemini_reply.text,
                "language": gemini_reply.language,
                "timestamp": ai_msg.timestamp.isoformat(),
                "processing_status": "COMPLETED",
                "processing_duration": gemini_reply.duration_sec,
                "audio_status": "PENDING",
                "response_id": response_id,
            },
        },
    )

    # Step 6: Text-to-Speech Synthesis
    try:
        tts_result = await tts_service.synthesize(
            text=gemini_reply.text,
            language=gemini_reply.language,
            voice_en=runtime.tts_voice_en,
            voice_hi=runtime.tts_voice_hi,
            speaking_rate=runtime.tts_speaking_rate,
            target_sample_rate=settings.TTS_OUTPUT_SAMPLE_RATE,
        )
    except Exception as exc:
        ai_msg.audio_status = "FAILED"
        db.commit()
        _set_device_state(db, device_id, "LISTENING")
        await _emit_log_and_event(
            db=db,
            level="ERROR",
            event_type="AUDIO",
            dashboard_event="TTS_FAILED",
            message=f"TTS synthesis failed: {exc}",
            device_id=device_id,
            data={"response_id": response_id},
        )
        raise

    out_audio_record = audio_service.save_audio_record(
        db=db,
        device_id=device_id,
        audio_bytes=tts_result.wav_bytes,
        audio_type="AI_RESPONSE",
        audio_format="pcm_s16le",
        sample_rate=tts_result.sample_rate,
        channels=tts_result.channels,
        duration=tts_result.duration_sec,
        conversation_id=conv.id,
        response_id=response_id,
        processing_status="GENERATED",
        retention_enabled=runtime.audio_retention_enabled,
        retention_seconds=runtime.audio_retention_seconds,
        extension="wav",
    )

    ai_msg.audio_status = "GENERATED"
    db.commit()

    await _emit_log_and_event(
        db=db,
        level="INFO",
        event_type="AUDIO",
        dashboard_event="AUDIO_GENERATED",
        message=(
            f"Audio generated ({tts_result.voice}, {tts_result.duration_sec:.2f}s, "
            f"{len(tts_result.pcm_bytes)} PCM bytes)."
        ),
        device_id=device_id,
        data={
            "response_id": response_id,
            "audio_id": out_audio_record.audio_id,
            "voice": tts_result.voice,
            "duration": tts_result.duration_sec,
            "byte_size": len(tts_result.pcm_bytes),
            "sample_rate": tts_result.sample_rate,
            "audio_status": "GENERATED",
        },
    )

    # Step 7: Stream Audio Response to ESP32 over WebSocket
    audio_status = "GENERATED"
    if stream_to_ws and ws_manager.is_device_connected(device_id):
        _set_device_state(db, device_id, "SPEAKING")
        chunk_size = settings.WS_AUDIO_CHUNK_SIZE
        pcm = tts_result.pcm_bytes
        total_bytes = len(pcm)
        total_chunks = math.ceil(total_bytes / chunk_size) if total_bytes > 0 else 0

        await ws_manager.send_json_to_device(
            device_id,
            {
                "type": "tts_start",
                "response_id": response_id,
                "conversation_id": conv.id,
                "session_id": conv.session_id,
                "audio_format": "pcm_s16le",
                "sample_rate": tts_result.sample_rate,
                "bit_depth": 16,
                "channels": tts_result.channels,
                "total_chunks": total_chunks,
                "total_bytes": total_bytes,
                "duration_ms": int(tts_result.duration_sec * 1000),
                "text": gemini_reply.text,
                "language": tts_result.language,
                "motion_command": "SPEAK_START",
            },
        )

        sent_ok = True
        pacing = 0.0 if settings.ENVIRONMENT == "testing" else settings.WS_DOWNLINK_PACING_SEC
        for seq in range(total_chunks):
            chunk = pcm[seq * chunk_size : (seq + 1) * chunk_size]
            frame = pack_binary_audio_frame(
                direction=AUDIO_DIR_DOWNLINK,
                stream_id=response_id,
                seq=seq,
                payload=chunk,
            )
            ok = await ws_manager.send_bytes_to_device(device_id, frame)
            if not ok:
                sent_ok = False
                break
            if pacing > 0 and seq + 1 < total_chunks:
                await asyncio.sleep(pacing)

        if sent_ok:
            await ws_manager.send_json_to_device(
                device_id,
                {
                    "type": "tts_end",
                    "response_id": response_id,
                    "total_chunks": total_chunks,
                    "total_bytes": total_bytes,
                    "motion_command": "SPEAK_STOP",
                },
            )
            audio_status = "SENT"
            ai_msg.audio_status = "SENT"
            audio_service.update_status(db, audio_id=out_audio_record.audio_id, status="SENT")
            db.commit()

            await _emit_log_and_event(
                db=db,
                level="INFO",
                event_type="AUDIO",
                dashboard_event="AUDIO_SENT",
                message=f"Audio sent to {device_id} ({total_chunks} chunks, {total_bytes} bytes).",
                device_id=device_id,
                data={
                    "response_id": response_id,
                    "audio_id": out_audio_record.audio_id,
                    "total_chunks": total_chunks,
                    "total_bytes": total_bytes,
                    "audio_status": "SENT",
                },
            )
        else:
            audio_status = "FAILED"
            ai_msg.audio_status = "FAILED"
            audio_service.update_status(db, audio_id=out_audio_record.audio_id, status="FAILED")
            _set_device_state(db, device_id, "LISTENING")
            db.commit()

            await _emit_log_and_event(
                db=db,
                level="ERROR",
                event_type="AUDIO",
                dashboard_event="AUDIO_SEND_FAILED",
                message=f"Failed transmitting audio stream to {device_id}.",
                device_id=device_id,
                data={"response_id": response_id, "audio_status": "FAILED"},
            )

    total_duration = round(time.perf_counter() - pipeline_start, 3)
    return ConversationPipelineResult(
        conversation_id=conv.id,
        session_id=conv.session_id,
        response_id=response_id,
        user_message=user_msg,
        ai_message=ai_msg,
        output_audio_id=out_audio_record.audio_id,
        audio_status=audio_status,
        total_duration_sec=total_duration,
    )
