"""Comprehensive automated tests for AI Humanoid Robot V2."""

import asyncio
import json
import os
import struct
import uuid
import zlib

import pytest


def _pack_uplink(stream_id: str, seq: int, payload: bytes) -> bytes:
    stream_hash = zlib.crc32(stream_id.encode("utf-8")) & 0xFFFFFFFF
    header = struct.pack("<2sBBIII", b"AR", 1, 1, stream_hash, seq, len(payload))
    return header + payload


def test_health_endpoint(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_dashboard_auth_and_protection(client, dash_headers):
    unauth = client.get("/api/devices")
    assert unauth.status_code == 401

    me = client.get("/api/auth/me", headers=dash_headers)
    assert me.status_code == 200
    assert me.json()["username"] == "testadmin"


def test_device_registration_auth_heartbeat_disconnect(client, dash_headers):
    # Unauthenticated registration must fail
    unauth_reg = client.post(
        "/api/devices/register",
        json={"device_id": "esp32-unauth", "device_name": "Bad", "device_type": "esp32"},
    )
    assert unauth_reg.status_code == 401

    # Authorized registration
    reg = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={
            "device_id": "esp32-unit-01",
            "device_name": "Test ESP32 Head",
            "device_type": "esp32",
            "firmware_version": "2.0.0",
        },
    )
    assert reg.status_code == 201
    reg_data = reg.json()
    device_token = reg_data["api_token"]
    assert device_token.startswith("ahr_dev_")

    # Ensure GET /api/devices never leaks api_token or hash
    listed = client.get("/api/devices", headers=dash_headers).json()
    matching = [d for d in listed if d["device_id"] == "esp32-unit-01"]
    assert len(matching) == 1
    assert "api_token" not in matching[0]
    assert "api_token_hash" not in matching[0]

    # Invalid heartbeat token rejected
    bad_hb = client.post(
        "/api/devices/esp32-unit-01/heartbeat",
        headers={"X-Device-Token": "wrong-token"},
        json={"wifi_signal": -55},
    )
    assert bad_hb.status_code == 401

    # Valid heartbeat marks ONLINE
    ok_hb = client.post(
        "/api/devices/esp32-unit-01/heartbeat",
        headers={"X-Device-Token": device_token},
        json={"wifi_signal": -52, "battery_level": 88.5, "operating_state": "LISTENING"},
    )
    assert ok_hb.status_code == 200
    assert ok_hb.json()["connection_status"] == "ONLINE"
    assert ok_hb.json()["wifi_signal"] == -52

    # Disconnect marks OFFLINE
    disc = client.post(
        "/api/devices/esp32-unit-01/disconnect",
        headers={"X-Device-Token": device_token},
        json={"reason": "Unit test complete"},
    )
    assert disc.status_code == 200
    assert disc.json()["connection_status"] == "OFFLINE"


def test_binary_audio_protocol_roundtrip():
    from app.utils.validators import (
        AUDIO_DIR_UPLINK,
        pack_binary_audio_frame,
        parse_binary_audio_frame,
    )

    pcm = b"\x01\x02" * 160
    packed = pack_binary_audio_frame(AUDIO_DIR_UPLINK, "stream-abc", 7, pcm)
    parsed = parse_binary_audio_frame(packed)
    assert parsed.seq == 7
    assert parsed.direction == AUDIO_DIR_UPLINK
    assert parsed.payload == pcm

    with pytest.raises(ValueError):
        parse_binary_audio_frame(b"BAD!" + packed[4:])


def test_tts_english_and_hindi_generation():
    from app.services.tts_service import tts_service

    en_res = asyncio.run(tts_service.synthesize("Hello, I am Aura.", language="en"))
    assert len(en_res.pcm_bytes) > 1000
    assert en_res.wav_bytes[:4] == b"RIFF"
    assert en_res.language == "en"
    assert en_res.duration_sec > 0.2

    hi_res = asyncio.run(tts_service.synthesize("नमस्ते, मैं आपकी कैसे मदद कर सकती हूँ?", language="hi"))
    assert len(hi_res.pcm_bytes) > 1000
    assert hi_res.language == "hi"
    assert hi_res.voice == "hi-IN-SwaraNeural"


@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
def test_live_gemini_stt_and_http_audio_upload(client, dash_headers):
    from app.services.gemini_service import gemini_service
    from app.services.tts_service import tts_service

    conn = asyncio.run(gemini_service.test_connection())
    assert conn["ok"] is True, f"Gemini connection failed: {conn}"

    # Register a test device
    reg = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={
            "device_id": "sim-upload-01",
            "device_name": "Upload Test Simulator",
            "device_type": "simulator",
        },
    ).json()

    # Synthesize real spoken WAV audio
    tts_audio = asyncio.run(
        tts_service.synthesize("Hello robot, what is two plus two?", language="en")
    )

    upload = client.post(
        "/api/audio/upload",
        headers={"X-Device-Token": reg["api_token"]},
        data={
            "device_id": "sim-upload-01",
            "session_id": "upload-session-1",
            "audio_format": "wav",
            "sample_rate": "16000",
            "channels": "1",
        },
        files={"file": ("question.wav", tts_audio.wav_bytes, "audio/wav")},
    )
    assert upload.status_code == 200, upload.text
    payload = upload.json()
    assert payload["recognized_text"]
    assert payload["ai_response_text"]
    assert payload["audio_status"] == "GENERATED"

    # Verify temporary audio download works
    dl = client.get(f"/api/audio/{payload['output_audio_id']}/download", headers=dash_headers)
    assert dl.status_code == 200
    assert dl.content[:4] == b"RIFF"


@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
def test_websocket_end_to_end_and_dashboard_metrics(client, dash_headers):
    from app.services.tts_service import tts_service

    # Register simulator device
    reg = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={
            "device_id": "sim-ws-01",
            "device_name": "WebSocket Test Simulator",
            "device_type": "simulator",
        },
    ).json()
    dev_token = reg["api_token"]
    dash_token = dash_headers["Authorization"].split(" ", 1)[1]

    # Prepare spoken PCM
    spoken = asyncio.run(
        tts_service.synthesize("Tell me your name in one short sentence.", language="en")
    )

    dashboard_events = []
    received_downlink_pcm = bytearray()
    response_id = None

    with client.websocket_connect(f"/ws/dashboard?token={dash_token}") as dash_ws:
        first_evt = dash_ws.receive_json()
        assert first_evt["event"] == "DASHBOARD_CONNECTED"

        with client.websocket_connect(
            f"/ws/device/sim-ws-01",
            headers={"X-Device-Token": dev_token},
        ) as dev_ws:
            auth_ok = dev_ws.receive_json()
            assert auth_ok["type"] == "auth_ok"

            stream_id = f"test-stream-{uuid.uuid4().hex[:8]}"
            session_id = "ws-session-1"
            dev_ws.send_json(
                {
                    "type": "audio_start",
                    "session_id": session_id,
                    "stream_id": stream_id,
                    "audio_format": "pcm_s16le",
                    "sample_rate": 16000,
                    "bit_depth": 16,
                    "channels": 1,
                }
            )
            start_ack = dev_ws.receive_json()
            assert start_ack["type"] == "audio_start_ack"

            chunk_size = 2048
            chunks = [
                spoken.pcm_bytes[i : i + chunk_size]
                for i in range(0, len(spoken.pcm_bytes), chunk_size)
            ]
            for seq, chunk in enumerate(chunks):
                dev_ws.send_bytes(_pack_uplink(stream_id, seq, chunk))
                ack = dev_ws.receive_json()
                assert ack["type"] == "audio_ack"
                assert ack["seq"] == seq

            dev_ws.send_json(
                {
                    "type": "audio_end",
                    "session_id": session_id,
                    "stream_id": stream_id,
                    "total_chunks": len(chunks),
                    "total_bytes": len(spoken.pcm_bytes),
                }
            )

            # Receive TTS stream
            while True:
                msg = dev_ws.receive()
                if "bytes" in msg and msg["bytes"] is not None:
                    received_downlink_pcm.extend(msg["bytes"][16:])
                elif "text" in msg and msg["text"] is not None:
                    data = json.loads(msg["text"])
                    if data["type"] == "tts_start":
                        response_id = data["response_id"]
                        dev_ws.send_json(
                            {
                                "type": "playback_status",
                                "response_id": response_id,
                                "status": "received",
                            }
                        )
                    elif data["type"] == "tts_end":
                        dev_ws.send_json(
                            {
                                "type": "playback_status",
                                "response_id": response_id,
                                "status": "completed",
                            }
                        )
                    elif data["type"] == "resume_listening":
                        break

        assert response_id is not None
        assert len(received_downlink_pcm) > 1000

        # Drain dashboard WebSocket events emitted during the turn
        for _ in range(12):
            try:
                evt = dash_ws.receive_json()
                dashboard_events.append(evt["event"])
                if evt["event"] == "PLAYBACK_COMPLETED":
                    break
            except Exception:
                break

    for expected_evt in (
        "DEVICE_CONNECTED",
        "VOICE_RECEIVED",
        "TRANSCRIPTION_COMPLETED",
        "AI_RESPONSE_GENERATED",
        "AUDIO_GENERATED",
        "AUDIO_SENT",
        "PLAYBACK_COMPLETED",
    ):
        assert expected_evt in dashboard_events, f"Missing {expected_evt} in {dashboard_events}"

    # Verify conversation storage, dashboard metrics, and settings
    convs = client.get("/api/conversations", headers=dash_headers).json()
    assert len(convs) >= 1
    conv_detail = client.get(f"/api/conversations/{convs[0]['id']}", headers=dash_headers).json()
    assert len(conv_detail["messages"]) >= 2

    overview = client.get("/api/dashboard/overview", headers=dash_headers).json()
    assert overview["questions_processed"] >= 1
    assert overview["ai_responses_generated"] >= 1

    settings_resp = client.get("/api/settings", headers=dash_headers)
    assert settings_resp.status_code == 200
    assert "gemini_api_key" not in json.dumps(settings_resp.json()).lower()
