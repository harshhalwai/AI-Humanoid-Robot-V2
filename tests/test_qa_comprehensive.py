"""Comprehensive QA Automation Suite covering Phases 3, 4, 5, 6, 7, 8, 12, 13, and 14."""

import asyncio
import json
import os
import struct
import time
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest


def _pack_uplink(stream_id: str, seq: int, payload: bytes) -> bytes:
    stream_hash = zlib.crc32(stream_id.encode("utf-8")) & 0xFFFFFFFF
    header = struct.pack("<2sBBIII", b"AR", 1, 1, stream_hash, seq, len(payload))
    return header + payload


# ---------------------------------------------------------------------------
# Phase 3 & 4: Backend HTTP Status Codes, Validation, DB Persistence & Cleanup
# ---------------------------------------------------------------------------
def test_http_status_codes_and_validation(client, dash_headers):
    # 201 Created on new device, 409 Conflict on duplicate without rotate_token, 200 with rotate_token
    dev_id = f"qa-dev-{uuid.uuid4().hex[:6]}"
    r1 = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={"device_id": dev_id, "device_name": "QA Device", "device_type": "simulator"},
    )
    assert r1.status_code == 201

    r_dup = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={"device_id": dev_id, "device_name": "QA Device", "device_type": "simulator"},
    )
    assert r_dup.status_code == 409

    r_rot = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={
            "device_id": dev_id,
            "device_name": "QA Device Rotated",
            "device_type": "simulator",
            "rotate_token": True,
        },
    )
    assert r_rot.status_code == 200
    rotated_token = r_rot.json()["api_token"]
    assert rotated_token != r1.json()["api_token"]

    # Old token rejected (401), rotated token accepted (200)
    assert (
        client.post(
            f"/api/devices/{dev_id}/heartbeat",
            headers={"X-Device-Token": r1.json()["api_token"]},
            json={"wifi_signal": -50},
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"/api/devices/{dev_id}/heartbeat",
            headers={"X-Device-Token": rotated_token},
            json={"wifi_signal": -50},
        ).status_code
        == 200
    )

    # 404 Not Found
    assert client.get("/api/devices/non-existent-id-999", headers=dash_headers).status_code == 404
    assert client.get("/api/conversations/999999", headers=dash_headers).status_code == 404
    assert client.get("/api/audio/non-existent-audio", headers=dash_headers).status_code == 404

    # 422 Validation errors (invalid device_id characters, invalid TTS speaking rate)
    bad_dev = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={"device_id": "bad id with spaces!", "device_name": "X", "device_type": "esp32"},
    )
    assert bad_dev.status_code == 422

    bad_settings = client.put(
        "/api/settings",
        headers=dash_headers,
        json={
            "robot_system_prompt": "Valid prompt length here.",
            "stt_provider": "auto",
            "tts_provider": "edge",
            "tts_voice_en": "en-US-AriaNeural",
            "tts_voice_hi": "hi-IN-SwaraNeural",
            "tts_speaking_rate": "INVALID_RATE",
            "audio_retention_enabled": True,
            "audio_retention_seconds": 900,
            "operating_mode": "CONTINUOUS_HALF_DUPLEX",
        },
    )
    assert bad_settings.status_code == 422

    # 400 Unsupported audio format & empty upload & 413 Oversized upload
    bad_fmt = client.post(
        "/api/audio/upload",
        headers={"X-Device-Token": rotated_token},
        data={"device_id": dev_id, "audio_format": "flac_unsupported"},
        files={"file": ("clip.flac", b"1234", "application/octet-stream")},
    )
    assert bad_fmt.status_code == 400

    corrupt_wav = client.post(
        "/api/audio/upload",
        headers={"X-Device-Token": rotated_token},
        data={"device_id": dev_id, "audio_format": "wav"},
        files={"file": ("corrupt.wav", b"NOT_A_VALID_RIFF_WAV_FILE_DATA", "audio/wav")},
    )
    assert corrupt_wav.status_code == 422

    oversized = client.post(
        "/api/audio/upload",
        headers={"X-Device-Token": rotated_token},
        data={"device_id": dev_id, "audio_format": "wav"},
        files={"file": ("big.wav", b"\x00" * (10 * 1024 * 1024 + 100), "audio/wav")},
    )
    assert oversized.status_code == 413


def test_security_expired_token_sqli_rate_limiter_and_db_cleanup(client, dash_headers):
    from fastapi import HTTPException
    from app.config import Settings
    from app.core.security import SlidingWindowRateLimiter, create_dashboard_token, verify_dashboard_token
    from app.database import SessionLocal
    from app.models.audio import AudioRecord
    from app.services.audio_service import audio_service

    # Expired token test
    from app.config import get_settings
    orig_hours = get_settings().AUTH_TOKEN_EXPIRE_HOURS
    get_settings().AUTH_TOKEN_EXPIRE_HOURS = -1
    try:
        expired_tok = create_dashboard_token("testadmin")
        assert verify_dashboard_token(expired_tok) is None
        assert client.get("/api/devices", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401
    finally:
        get_settings().AUTH_TOKEN_EXPIRE_HOURS = orig_hours

    # Rate limiter 429 enforcement
    rl = SlidingWindowRateLimiter(max_requests_per_minute=3)
    rl.check("10.0.0.9")
    rl.check("10.0.0.9")
    rl.check("10.0.0.9")
    with pytest.raises(HTTPException) as exc:
        rl.check("10.0.0.9")
    assert exc.value.status_code == 429

    # SQL injection attempt in query search safely parameterized
    sqli = client.get(
        "/api/dashboard/activity",
        headers=dash_headers,
        params={"search": "' OR '1'='1'; DROP TABLE devices; --"},
    )
    assert sqli.status_code == 200
    assert client.get("/api/devices", headers=dash_headers).status_code == 200

    # Render postgres:// normalization test
    s = Settings(DATABASE_URL="postgres://user:pass@dpg-host:5432/mydb")
    assert s.DATABASE_URL == "postgresql+psycopg://user:pass@dpg-host:5432/mydb"

    # Ephemeral audio TTL cleanup test
    db = SessionLocal()
    try:
        rec = audio_service.save_audio_record(
            db=db,
            device_id="qa-cleanup",
            audio_bytes=b"RIFFtestbytes",
            audio_type="AI_RESPONSE",
            audio_format="wav",
            retention_enabled=True,
            retention_seconds=1,
        )
        file_path = Path(rec.storage_reference)
        assert file_path.exists()
        rec.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        db.commit()
        removed = audio_service.cleanup_expired_audio(db)
        assert removed >= 1
        assert not file_path.exists()
        db.refresh(rec)
        assert rec.processing_status == "EXPIRED"
        assert rec.storage_reference is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Phase 5 & 7: Gemini & TTS Edge Cases
# ---------------------------------------------------------------------------
def test_gemini_and_tts_edge_cases():
    from app.database import SessionLocal
    from app.services.gemini_service import GeminiService
    from app.services.tts_service import tts_service

    gs = GeminiService()
    db = SessionLocal()
    try:
        # Empty user message rejected cleanly
        with pytest.raises(ValueError):
            asyncio.run(gs.generate_reply(db=db, conversation_id=1, user_text="   "))
    finally:
        db.close()

    # Empty TTS text rejected cleanly
    with pytest.raises(ValueError):
        asyncio.run(tts_service.synthesize("   "))

    # Special characters & zero-width noise handled cleanly (either valid spoken audio or clean ValueError)
    sp_res = asyncio.run(tts_service.synthesize("Hello! @# 100%"))
    assert len(sp_res.pcm_bytes) > 500
    with pytest.raises(ValueError):
        asyncio.run(tts_service.synthesize("\u200b\u200c\u200d"))

    # Hinglish & special characters TTS synthesis works and cleans temp MP3s
    hinglish_res = asyncio.run(
        tts_service.synthesize("Namaste! Main Aura hoon — temperature 25°C hai.", language="en")
    )
    assert len(hinglish_res.pcm_bytes) > 1000
    assert hinglish_res.wav_bytes[:4] == b"RIFF"


@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
def test_gemini_live_bilingual_context_and_error_handling():
    from app.config import get_settings
    from app.database import SessionLocal
    from app.services.conversation_service import get_or_create_conversation
    from app.services.gemini_service import GeminiService
    from app.models.message import Message
    from google.genai import errors as genai_errors

    gs = GeminiService()
    db = SessionLocal()
    try:
        conv = get_or_create_conversation(db, device_id="qa-gemini", session_id=f"qa-ctx-{uuid.uuid4().hex[:6]}")
        req_id = f"dedup-{uuid.uuid4().hex[:8]}"

        # Turn 1: English with memory fact
        r1 = asyncio.run(
            gs.generate_reply(
                db=db,
                conversation_id=conv.id,
                user_text="Remember my favorite color is emerald green.",
                language="en",
                request_id=req_id,
            )
        )
        assert r1.text
        assert r1.deduplicated is False
        db.add(Message(conversation_id=conv.id, device_id="qa-gemini", sender="USER", message_text="Remember my favorite color is emerald green.", language="en"))
        db.add(Message(conversation_id=conv.id, device_id="qa-gemini", sender="AI", message_text=r1.text, language="en"))
        db.commit()

        # Deduplication verification: same request_id returns cached without extra API call
        r1_dup = asyncio.run(
            gs.generate_reply(
                db=db,
                conversation_id=conv.id,
                user_text="Remember my favorite color is emerald green.",
                language="en",
                request_id=req_id,
            )
        )
        assert r1_dup.deduplicated is True
        assert r1_dup.text == r1.text

        # Turn 2: Context recall
        r2 = asyncio.run(
            gs.generate_reply(
                db=db,
                conversation_id=conv.id,
                user_text="What is my favorite color?",
                language="en",
            )
        )
        assert "emerald" in r2.text.lower() or "green" in r2.text.lower()

        # Turn 3: Hindi
        r_hi = asyncio.run(
            gs.generate_reply(
                db=db,
                conversation_id=conv.id,
                user_text="भारत की राजधानी क्या है?",
                language="hi",
            )
        )
        assert r_hi.text
        assert r_hi.language == "hi"

        # Turn 4: Hinglish & special characters
        r_hinglish = asyncio.run(
            gs.generate_reply(
                db=db,
                conversation_id=conv.id,
                user_text="Aaj weather kaisa hai? Tell me @ 100%!",
                language="en",
            )
        )
        assert r_hinglish.text
    finally:
        db.close()

    # Invalid API key test via isolated settings override
    settings = get_settings()
    orig_key = settings.GEMINI_API_KEY
    try:
        settings.GEMINI_API_KEY = "INVALID_TEST_API_KEY_0000"
        res_bad = asyncio.run(gs.test_connection())
        assert res_bad["ok"] is False

        settings.GEMINI_API_KEY = ""
        res_missing = asyncio.run(gs.test_connection())
        assert res_missing["ok"] is False
    finally:
        settings.GEMINI_API_KEY = orig_key


# ---------------------------------------------------------------------------
# Phase 6: STT Silence, Hindi & Corrupted Audio Handling
# ---------------------------------------------------------------------------
@pytest.mark.skipif(not os.getenv("GEMINI_API_KEY"), reason="GEMINI_API_KEY not set")
def test_stt_hindi_and_silence(client, dash_headers):
    from app.services.stt_service import stt_service
    from app.services.tts_service import tts_service
    from app.utils.audio_converter import pcm_to_wav_bytes

    # Hindi speech recognition via Gemini multimodal STT
    hi_tts = asyncio.run(tts_service.synthesize("मेरा नाम आरा है।", language="hi"))
    hi_stt = asyncio.run(stt_service.transcribe_wav(hi_tts.wav_bytes, provider_override="gemini"))
    assert hi_stt.text
    assert hi_stt.language == "hi"

    # Pure silence WAV -> empty transcript -> 422 on upload
    silent_pcm = b"\x00\x00" * 16000  # 1s silence
    silent_wav, _ = pcm_to_wav_bytes(silent_pcm, sample_rate=16000)

    reg = client.post(
        "/api/devices/register",
        headers=dash_headers,
        json={"device_id": "qa-silence-01", "device_name": "Silence Tester", "device_type": "simulator"},
    ).json()
    resp = client.post(
        "/api/audio/upload",
        headers={"X-Device-Token": reg["api_token"]},
        data={"device_id": "qa-silence-01", "audio_format": "wav"},
        files={"file": ("silence.wav", silent_wav, "audio/wav")},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Phase 8 & 13: WebSocket Edge Cases, Sequence Deduplication, & Multi-Device Load
# ---------------------------------------------------------------------------
def test_websocket_security_malformed_duplicate_seq_and_multi_device(client, dash_headers):
    # Register 5 simulator devices for concurrent multi-device & sequence testing
    tokens = {}
    for i in range(5):
        did = f"qa-ws-load-{i}"
        r = client.post(
            "/api/devices/register",
            headers=dash_headers,
            json={
                "device_id": did,
                "device_name": f"Load Sim {i}",
                "device_type": "simulator",
                "rotate_token": True,
            },
        )
        assert r.status_code in (200, 201)
        tokens[did] = r.json()["api_token"]

    # Invalid device token rejected
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/device/qa-ws-load-0", headers={"X-Device-Token": "bad-token"}):
            pass

    # Unauthorized dashboard WS rejected
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/dashboard?token=bad.jwt.token"):
            pass

    # Malformed JSON, unexpected binary frame, duplicate & missing sequence numbers
    with client.websocket_connect("/ws/device/qa-ws-load-0", headers={"X-Device-Token": tokens["qa-ws-load-0"]}) as ws:
        assert ws.receive_json()["type"] == "auth_ok"

        ws.send_text("{not-valid-json")
        err_msg = ws.receive_json()
        assert err_msg["type"] == "error"

        # Binary frame without audio_start
        ws.send_bytes(_pack_uplink("missing-stream", 0, b"\x01\x02" * 40))
        ack_err = ws.receive_json()
        assert ack_err["status"] == "error"

        # Valid audio_start + seq 0 + duplicate seq 0 + gap seq 2
        sid = "seq-test-stream"
        ws.send_json({"type": "audio_start", "session_id": "s1", "stream_id": sid, "sample_rate": 16000, "bit_depth": 16, "channels": 1})
        assert ws.receive_json()["type"] == "audio_start_ack"

        ws.send_bytes(_pack_uplink(sid, 0, b"\x01\x02" * 80))
        assert ws.receive_json()["status"] == "ok"

        ws.send_bytes(_pack_uplink(sid, 0, b"\x01\x02" * 80))
        assert ws.receive_json()["status"] == "duplicate"

        ws.send_bytes(_pack_uplink(sid, 2, b"\x01\x02" * 80))
        assert ws.receive_json()["status"] == "ok"

    # Superseding WebSocket connection must keep device ONLINE
    with client.websocket_connect("/ws/device/qa-ws-load-1", headers={"X-Device-Token": tokens["qa-ws-load-1"]}) as ws_old:
        assert ws_old.receive_json()["type"] == "auth_ok"
        with client.websocket_connect("/ws/device/qa-ws-load-1", headers={"X-Device-Token": tokens["qa-ws-load-1"]}) as ws_new:
            assert ws_new.receive_json()["type"] == "auth_ok"
            # Verify device stays ONLINE even as ws_old is superseded
            ws_new.send_json({"type": "heartbeat", "wifi_signal": -44})
            assert ws_new.receive_json()["type"] == "heartbeat_ack"
            dev_state = client.get("/api/devices/qa-ws-load-1", headers=dash_headers).json()
            assert dev_state["connection_status"] == "ONLINE"

    # 5 simultaneous devices connected & sending heartbeats
    start_t = time.perf_counter()
    sockets = []
    try:
        for i in range(5):
            did = f"qa-ws-load-{i}"
            sock = client.websocket_connect(f"/ws/device/{did}", headers={"X-Device-Token": tokens[did]})
            ws_conn = sock.__enter__()
            assert ws_conn.receive_json()["type"] == "auth_ok"
            ws_conn.send_json({"type": "heartbeat", "wifi_signal": -50 - i})
            assert ws_conn.receive_json()["type"] == "heartbeat_ack"
            sockets.append((sock, ws_conn))

        ov = client.get("/api/dashboard/overview", headers=dash_headers).json()
        assert ov["connected_devices"] >= 5
        assert ov["simulator_devices_online"] >= 5
    finally:
        for sock, _ in sockets:
            sock.__exit__(None, None, None)
    elapsed = time.perf_counter() - start_t
    assert elapsed < 10.0


# ---------------------------------------------------------------------------
# Phase 14: Deployment Configuration Verification
# ---------------------------------------------------------------------------
def test_deployment_configs_have_no_hardcoded_localhost_or_secrets():
    root = Path(__file__).resolve().parent.parent
    render_yaml = (root / "render.yaml").read_text(encoding="utf-8")
    dockerfile = (root / "backend" / "Dockerfile").read_text(encoding="utf-8")
    env_example = (root / "backend" / ".env.example").read_text(encoding="utf-8")

    assert "healthCheckPath: /api/health" in render_yaml
    assert "alembic upgrade head" in dockerfile
    assert "uvicorn app.main:app" in dockerfile
    assert "localhost" not in render_yaml
    assert "127.0.0.1" not in render_yaml
    assert "AQ.Ab8" not in render_yaml
    assert "AQ.Ab8" not in env_example
    assert "AQ.Ab8" not in (root / "frontend" / ".env.example").read_text(encoding="utf-8")
