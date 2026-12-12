"""WebSocket endpoints for ESP32/simulator devices and real-time dashboard."""

import asyncio
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.logging import create_system_log
from app.core.security import verify_dashboard_credentials, verify_device_token
from app.core.websocket_manager import ws_manager
from app.database import SessionLocal
from app.models.audio import AudioRecord
from app.models.device import Device
from app.models.message import Message
from app.schemas.device import DeviceResponse
from app.services.conversation_service import process_text_prompt, process_voice_audio
from app.utils.validators import (
    AUDIO_DIR_UPLINK,
    compute_stream_hash,
    parse_binary_audio_frame,
    validate_pcm_parameters,
)

logger = logging.getLogger("ai_robot_v2.ws_routes")

router = APIRouter(tags=["WebSockets"])


@dataclass
class UplinkAudioBuffer:
    stream_id: str
    session_id: str
    stream_hash: int
    audio_format: str = "pcm_s16le"
    sample_rate: int = 16000
    bit_depth: int = 16
    channels: int = 1
    expected_seq: int = 0
    chunks: bytearray = field(default_factory=bytearray)
    chunk_count: int = 0
    received_seqs: set[int] = field(default_factory=set)
    missing_seqs: list[int] = field(default_factory=list)


def _extract_ws_device_token(websocket: WebSocket) -> Optional[str]:
    header_token = websocket.headers.get("x-device-token")
    if header_token:
        return header_token.strip()
    auth = websocket.headers.get("authorization")
    if auth and auth.lower().startswith("bearer "):
        return auth[7:].strip()
    query_token = websocket.query_params.get("token")
    if query_token:
        return query_token.strip()
    return None


@router.websocket("/ws/device/{device_id}")
async def device_websocket(websocket: WebSocket, device_id: str) -> None:
    """Authenticated bidirectional binary+JSON WebSocket for ESP32 & Simulator."""
    settings = get_settings()
    db: Session = SessionLocal()
    active_streams: dict[int, UplinkAudioBuffer] = {}

    try:
        device = db.query(Device).filter(Device.device_id == device_id).first()
        if not device:
            await websocket.close(code=4004, reason="Unknown device_id")
            return

        raw_token = _extract_ws_device_token(websocket)
        if raw_token is not None:
            # Validate header/query token BEFORE accepting or registering in ws_manager
            if not verify_device_token(raw_token, device.api_token_hash):
                await websocket.close(code=4001, reason="Invalid device token")
                return
            await ws_manager.connect_device(device_id, websocket)
        else:
            # Fallback: accept socket temporarily to receive JSON auth frame within 5s
            await websocket.accept()
            try:
                raw_msg = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
                auth_payload = json.loads(raw_msg)
                if auth_payload.get("type") == "auth":
                    raw_token = auth_payload.get("token")
            except Exception:
                await websocket.close(code=4001, reason="Authentication timeout")
                return

            if not raw_token or not verify_device_token(raw_token, device.api_token_hash):
                await websocket.send_json({"type": "error", "code": "AUTH_FAILED", "detail": "Invalid token"})
                await websocket.close(code=4001, reason="Invalid device token")
                return
            # Register verified socket cleanly (superseding any older socket for this device_id)
            async with ws_manager._lock:
                old = ws_manager.device_connections.get(device_id)
                if old and old is not websocket:
                    try:
                        await old.close(code=1000, reason="Superseded by new connection")
                    except Exception:
                        pass
                ws_manager.device_connections[device_id] = websocket

        now = datetime.now(timezone.utc)
        client_ip = websocket.client.host if websocket.client else device.ip_address
        device.connection_status = "ONLINE"
        device.operating_state = "LISTENING"
        device.connected_at = now
        device.last_heartbeat = now
        if client_ip:
            device.ip_address = client_ip
        device.updated_at = now
        db.commit()
        db.refresh(device)

        await websocket.send_json(
            {
                "type": "auth_ok",
                "device_id": device.device_id,
                "device_name": device.device_name,
                "server_time": now.isoformat(),
                "audio_config": {
                    "uplink_format": "pcm_s16le",
                    "downlink_format": "pcm_s16le",
                    "sample_rate": settings.TTS_OUTPUT_SAMPLE_RATE,
                    "bit_depth": 16,
                    "channels": 1,
                },
            }
        )

        log_entry = create_system_log(
            db=db,
            log_level="INFO",
            event_type="CONNECTION",
            message=f"{device.device_name} ({device.device_id}, {device.device_type}) connected.",
            device_id=device.device_id,
            metadata={"ip_address": device.ip_address, "device_type": device.device_type},
        )
        await ws_manager.broadcast_dashboard(
            event="DEVICE_CONNECTED",
            device_id=device.device_id,
            data={
                "device": DeviceResponse.model_validate(device).model_dump(mode="json"),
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

        while True:
            message = await websocket.receive()
            msg_type = message.get("type")
            if msg_type == "websocket.disconnect":
                break

            if message.get("bytes") is not None:
                raw_bytes: bytes = message["bytes"]
                try:
                    if len(raw_bytes) > 65536:
                        raise ValueError("Binary audio frame exceeds 64KB chunk limit")
                    frame = parse_binary_audio_frame(raw_bytes)
                    if frame.direction != AUDIO_DIR_UPLINK:
                        raise ValueError("Unexpected audio direction on uplink")
                    buf = active_streams.get(frame.stream_hash)
                    if not buf:
                        raise ValueError("Received binary audio chunk for unknown stream_id; send audio_start first")

                    if frame.seq in buf.received_seqs:
                        await websocket.send_json(
                            {
                                "type": "audio_ack",
                                "stream_id": buf.stream_id,
                                "seq": frame.seq,
                                "status": "duplicate",
                            }
                        )
                        continue

                    stream_max_bytes = (
                        buf.sample_rate
                        * (buf.bit_depth // 8)
                        * buf.channels
                        * settings.WS_MAX_AUDIO_DURATION_SEC
                    )
                    if len(buf.chunks) + len(frame.payload) > stream_max_bytes:
                        raise ValueError("Audio stream exceeds maximum allowed recording duration")

                    if frame.seq > buf.expected_seq:
                        gap = list(range(buf.expected_seq, frame.seq))
                        buf.missing_seqs.extend(gap)
                        logger.warning("[%s] Missing audio sequence(s) %s on stream %s", device_id, gap, buf.stream_id)

                    buf.received_seqs.add(frame.seq)
                    buf.chunks.extend(frame.payload)
                    buf.chunk_count += 1
                    if frame.seq >= buf.expected_seq:
                        buf.expected_seq = frame.seq + 1
                    await websocket.send_json(
                        {
                            "type": "audio_ack",
                            "stream_id": buf.stream_id,
                            "seq": frame.seq,
                            "status": "ok",
                        }
                    )
                except Exception as exc:
                    logger.warning("[%s] Binary frame error: %s", device_id, exc)
                    await websocket.send_json(
                        {"type": "audio_ack", "seq": -1, "status": "error", "detail": str(exc)}
                    )

            elif message.get("text") is not None:
                try:
                    payload = json.loads(message["text"])
                except json.JSONDecodeError:
                    await websocket.send_json({"type": "error", "detail": "Invalid JSON control frame"})
                    continue

                evt_type = payload.get("type")

                if evt_type == "auth":
                    # Client already authenticated during WS handshake; acknowledge gracefully
                    await websocket.send_json({"type": "auth_ok", "device_id": device_id, "already_authenticated": True})
                    continue

                if evt_type == "heartbeat":
                    hb_now = datetime.now(timezone.utc)
                    device = db.query(Device).filter(Device.device_id == device_id).first()
                    if device:
                        device.last_heartbeat = hb_now
                        device.connection_status = "ONLINE"
                        if payload.get("wifi_signal") is not None:
                            device.wifi_signal = int(payload["wifi_signal"])
                        if payload.get("battery_level") is not None:
                            device.battery_level = float(payload["battery_level"])
                        if payload.get("firmware_version"):
                            device.firmware_version = str(payload["firmware_version"])
                        if payload.get("operating_state"):
                            device.operating_state = str(payload["operating_state"])
                        device.updated_at = hb_now
                        db.commit()
                        db.refresh(device)
                        await ws_manager.broadcast_dashboard(
                            event="DEVICE_HEARTBEAT",
                            device_id=device.device_id,
                            data={"device": DeviceResponse.model_validate(device).model_dump(mode="json")},
                        )
                    await websocket.send_json({"type": "heartbeat_ack", "timestamp": hb_now.isoformat()})

                elif evt_type == "audio_start":
                    stream_id = str(payload.get("stream_id", "")).strip()
                    session_id = str(payload.get("session_id", f"{device_id}-default")).strip()
                    audio_format = str(payload.get("audio_format", "pcm_s16le"))
                    sample_rate = int(payload.get("sample_rate", 16000))
                    bit_depth = int(payload.get("bit_depth", 16))
                    channels = int(payload.get("channels", 1))
                    try:
                        validate_pcm_parameters(sample_rate, bit_depth, channels)
                        s_hash = compute_stream_hash(stream_id)
                        active_streams[s_hash] = UplinkAudioBuffer(
                            stream_id=stream_id,
                            session_id=session_id,
                            stream_hash=s_hash,
                            audio_format=audio_format,
                            sample_rate=sample_rate,
                            bit_depth=bit_depth,
                            channels=channels,
                        )
                        await websocket.send_json(
                            {"type": "audio_start_ack", "stream_id": stream_id, "status": "ready"}
                        )
                    except Exception as exc:
                        await websocket.send_json(
                            {"type": "error", "code": "INVALID_AUDIO_START", "detail": str(exc)}
                        )

                elif evt_type == "audio_end":
                    stream_id = str(payload.get("stream_id", "")).strip()
                    s_hash = compute_stream_hash(stream_id)
                    buf = active_streams.pop(s_hash, None)
                    if not buf or not buf.chunks:
                        await websocket.send_json(
                            {
                                "type": "error",
                                "code": "EMPTY_AUDIO_STREAM",
                                "detail": f"No audio data received for stream {stream_id}",
                            }
                        )
                        await websocket.send_json({"type": "resume_listening", "reason": "empty_stream"})
                        continue

                    try:
                        result = await process_voice_audio(
                            db=db,
                            device_id=device_id,
                            session_id=buf.session_id,
                            audio_bytes=bytes(buf.chunks),
                            audio_format=buf.audio_format,
                            sample_rate=buf.sample_rate,
                            channels=buf.channels,
                            stream_id=buf.stream_id,
                            stream_to_ws=True,
                        )
                        await websocket.send_json(
                            {
                                "type": "turn_processed",
                                "stream_id": stream_id,
                                "response_id": result.response_id,
                                "recognized_text": result.user_message.message_text,
                                "ai_response_text": result.ai_message.message_text,
                                "language": result.ai_message.language,
                            }
                        )
                    except Exception as exc:
                        logger.error("[%s] Voice pipeline error: %s", device_id, exc)
                        await websocket.send_json(
                            {"type": "pipeline_error", "stream_id": stream_id, "detail": str(exc)}
                        )
                        await websocket.send_json({"type": "resume_listening", "reason": "pipeline_error"})

                elif evt_type == "text_input":
                    text = str(payload.get("text", "")).strip()
                    session_id = str(payload.get("session_id", f"{device_id}-sim")).strip()
                    language = payload.get("language")
                    if not text:
                        await websocket.send_json({"type": "error", "detail": "Empty text_input"})
                        continue
                    try:
                        result = await process_text_prompt(
                            db=db,
                            device_id=device_id,
                            session_id=session_id,
                            text=text,
                            language=language,
                            stream_to_ws=True,
                        )
                        await websocket.send_json(
                            {
                                "type": "turn_processed",
                                "response_id": result.response_id,
                                "recognized_text": result.user_message.message_text,
                                "ai_response_text": result.ai_message.message_text,
                                "language": result.ai_message.language,
                            }
                        )
                    except Exception as exc:
                        logger.error("[%s] Text prompt pipeline error: %s", device_id, exc)
                        await websocket.send_json({"type": "pipeline_error", "detail": str(exc)})

                elif evt_type == "playback_status":
                    response_id = str(payload.get("response_id", "")).strip()
                    pb_status = str(payload.get("status", "")).lower()
                    detail = payload.get("detail")

                    status_map = {
                        "received": "RECEIVED",
                        "playing": "PLAYING",
                        "completed": "PLAYED",
                        "failed": "FAILED",
                    }
                    mapped = status_map.get(pb_status, "UNKNOWN")

                    msg_row = db.query(Message).filter(Message.response_id == response_id).first()
                    if msg_row:
                        msg_row.audio_status = mapped
                        db.commit()

                    aud_row = (
                        db.query(AudioRecord)
                        .filter(AudioRecord.response_id == response_id)
                        .order_by(AudioRecord.id.desc())
                        .first()
                    )
                    if aud_row:
                        aud_row.processing_status = mapped
                        db.commit()

                    if pb_status in ("completed", "failed"):
                        dev = db.query(Device).filter(Device.device_id == device_id).first()
                        if dev:
                            dev.operating_state = "LISTENING"
                            dev.updated_at = datetime.now(timezone.utc)
                            db.commit()
                        await websocket.send_json(
                            {"type": "resume_listening", "response_id": response_id, "motion_command": "IDLE"}
                        )

                    lvl = "ERROR" if pb_status == "failed" else "INFO"
                    evt_name = (
                        "PLAYBACK_COMPLETED"
                        if pb_status == "completed"
                        else ("PLAYBACK_FAILED" if pb_status == "failed" else "PLAYBACK_STATUS")
                    )
                    log_msg = f"Playback {pb_status} for {response_id}" + (f" ({detail})" if detail else ".")
                    pb_log = create_system_log(
                        db=db,
                        log_level=lvl,
                        event_type="AUDIO",
                        message=log_msg,
                        device_id=device_id,
                        metadata={"response_id": response_id, "audio_status": mapped},
                    )
                    await ws_manager.broadcast_dashboard(
                        event=evt_name,
                        device_id=device_id,
                        data={
                            "response_id": response_id,
                            "audio_status": mapped,
                            "operating_state": "LISTENING" if pb_status in ("completed", "failed") else "SPEAKING",
                            "log": {
                                "id": pb_log.id,
                                "device_id": pb_log.device_id,
                                "log_level": pb_log.log_level,
                                "event_type": pb_log.event_type,
                                "message": pb_log.message,
                                "timestamp": pb_log.timestamp.isoformat(),
                            },
                        },
                    )

    except WebSocketDisconnect:
        logger.info("WebSocketDisconnect from device %s", device_id)
    except Exception as exc:
        logger.exception("Unexpected error in device WebSocket %s: %s", device_id, exc)
    finally:
        await ws_manager.disconnect_device(device_id, websocket)
        try:
            # Only mark OFFLINE if no newer WebSocket connection has superseded this one
            if not ws_manager.is_device_connected(device_id):
                dev = db.query(Device).filter(Device.device_id == device_id).first()
                if dev and dev.connection_status == "ONLINE":
                    dev.connection_status = "OFFLINE"
                    dev.operating_state = "IDLE"
                    dev.updated_at = datetime.now(timezone.utc)
                    db.commit()
                    db.refresh(dev)
                    disc_log = create_system_log(
                        db=db,
                        log_level="WARNING",
                        event_type="CONNECTION",
                        message=f"Device {dev.device_id} disconnected.",
                        device_id=dev.device_id,
                    )
                    await ws_manager.broadcast_dashboard(
                        event="DEVICE_DISCONNECTED",
                        device_id=dev.device_id,
                        data={
                            "device": DeviceResponse.model_validate(dev).model_dump(mode="json"),
                            "log": {
                                "id": disc_log.id,
                                "device_id": disc_log.device_id,
                                "log_level": disc_log.log_level,
                                "event_type": disc_log.event_type,
                                "message": disc_log.message,
                                "timestamp": disc_log.timestamp.isoformat(),
                            },
                        },
                    )
        finally:
            db.close()


@router.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket) -> None:
    """Real-time event stream WebSocket for the React Dashboard."""
    token = websocket.query_params.get("token")
    api_key = websocket.headers.get("x-dashboard-key") or websocket.query_params.get("api_key")
    auth = websocket.headers.get("authorization")
    if not token and auth and auth.lower().startswith("bearer "):
        token = auth[7:].strip()

    user = verify_dashboard_credentials(token, api_key)
    if not user:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized dashboard connection")
        return

    await ws_manager.connect_dashboard(websocket)
    try:
        await websocket.send_json(
            {
                "event": "DASHBOARD_CONNECTED",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "device_id": None,
                "data": {"username": user},
            }
        )
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if msg.get("type") == "ping":
                await websocket.send_json({"event": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
            elif msg.get("type") == "motion_command":
                target_id = msg.get("device_id")
                cmd = msg.get("command")
                if target_id and cmd:
                    sent = await ws_manager.send_json_to_device(
                        target_id, {"type": "motion_command", "command": cmd}
                    )
                    await websocket.send_json(
                        {
                            "event": "MOTION_COMMAND_DISPATCHED",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "device_id": target_id,
                            "data": {"command": cmd, "delivered": sent},
                        }
                    )
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect_dashboard(websocket)
