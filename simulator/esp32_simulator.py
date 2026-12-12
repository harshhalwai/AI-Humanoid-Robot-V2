"""Simulated ESP32 DevKit V1 client for end-to-end testing without physical hardware.

Registers with device_type="simulator" so the dashboard clearly badges all
activity as SIMULATOR rather than physical ESP32 hardware.
"""

import argparse
import asyncio
import json
import os
import struct
import subprocess
import tempfile
import uuid
import zlib
from pathlib import Path

import edge_tts
import httpx
import imageio_ffmpeg
import websockets

AUDIO_FRAME_MAGIC = b"AR"
AUDIO_FRAME_VERSION = 1
AUDIO_DIR_UPLINK = 1
AUDIO_DIR_DOWNLINK = 2
AUDIO_HEADER_FORMAT = "<2sBBIII"
AUDIO_HEADER_SIZE = struct.calcsize(AUDIO_HEADER_FORMAT)


def pack_uplink_frame(stream_id: str, seq: int, payload: bytes) -> bytes:
    stream_hash = zlib.crc32(stream_id.encode("utf-8")) & 0xFFFFFFFF
    header = struct.pack(
        AUDIO_HEADER_FORMAT,
        AUDIO_FRAME_MAGIC,
        AUDIO_FRAME_VERSION,
        AUDIO_DIR_UPLINK,
        stream_hash,
        seq,
        len(payload),
    )
    return header + payload


def unpack_downlink_frame(data: bytes) -> tuple[int, int, bytes]:
    magic, version, direction, stream_hash, seq, length = struct.unpack(
        AUDIO_HEADER_FORMAT, data[:AUDIO_HEADER_SIZE]
    )
    if magic != AUDIO_FRAME_MAGIC or version != AUDIO_FRAME_VERSION or direction != AUDIO_DIR_DOWNLINK:
        raise ValueError("Invalid downlink audio frame header")
    payload = data[AUDIO_HEADER_SIZE:]
    if len(payload) != length:
        raise ValueError(f"Payload length mismatch ({len(payload)} != {length})")
    return stream_hash, seq, payload


async def synthesize_test_pcm(phrase: str, voice: str = "en-US-AriaNeural") -> bytes:
    """Generate real spoken 16kHz mono 16-bit PCM audio for testing STT."""
    with tempfile.TemporaryDirectory() as tmpdir:
        mp3_path = Path(tmpdir) / "speech.mp3"
        pcm_path = Path(tmpdir) / "speech.pcm"
        await edge_tts.Communicate(phrase, voice).save(str(mp3_path))
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run(
            [
                ffmpeg_exe,
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(mp3_path),
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-ar",
                "16000",
                "-ac",
                "1",
                str(pcm_path),
            ],
            check=True,
        )
        return pcm_path.read_bytes()


async def register_simulator(
    http_base: str,
    device_id: str,
    device_name: str,
    username: str,
    password: str,
) -> str:
    """Authenticate as dashboard operator and register the simulator device."""
    is_local = any(h in http_base for h in ("127.0.0.1", "localhost", "192.168.", "10."))
    async with httpx.AsyncClient(base_url=http_base, timeout=20.0, trust_env=not is_local) as client:
        login_resp = await client.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )
        login_resp.raise_for_status()
        jwt = login_resp.json()["access_token"]

        reg_resp = await client.post(
            "/api/devices/register",
            headers={"Authorization": f"Bearer {jwt}"},
            json={
                "device_id": device_id,
                "device_name": device_name,
                "device_type": "simulator",
                "firmware_version": "sim-2.0.0",
                "wifi_signal": -48,
                "battery_level": 100.0,
                "rotate_token": True,
            },
        )
        reg_resp.raise_for_status()
        token = reg_resp.json()["api_token"]
        print(f"[SIM] Registered '{device_id}' (device_type=simulator)")
        return token


async def run_voice_turn(
    ws,
    device_id: str,
    session_id: str,
    phrase: str,
    use_audio: bool = True,
    voice: str = "en-US-AriaNeural",
) -> dict:
    """Execute one full conversation turn and receive TTS audio + report playback."""
    if use_audio:
        print(f"[SIM] Synthesizing test speech audio: '{phrase}'")
        pcm_bytes = await synthesize_test_pcm(phrase, voice=voice)
        stream_id = f"sim-stream-{uuid.uuid4().hex[:10]}"
        await ws.send(
            json.dumps(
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
        )
        chunk_size = 1280
        chunks = [pcm_bytes[i : i + chunk_size] for i in range(0, len(pcm_bytes), chunk_size)]
        for seq, chunk in enumerate(chunks):
            await ws.send(pack_uplink_frame(stream_id, seq, chunk))
        await ws.send(
            json.dumps(
                {
                    "type": "audio_end",
                    "session_id": session_id,
                    "stream_id": stream_id,
                    "total_chunks": len(chunks),
                    "total_bytes": len(pcm_bytes),
                }
            )
        )
        print(f"[SIM] Sent {len(chunks)} binary PCM frames ({len(pcm_bytes)} bytes)")
    else:
        await ws.send(
            json.dumps(
                {
                    "type": "text_input",
                    "session_id": session_id,
                    "text": phrase,
                }
            )
        )
        print(f"[SIM] Sent documented test transcript: '{phrase}'")

    response_id = None
    received_pcm = bytearray()
    turn_info = {}
    reported_playing = False

    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=60.0)
        if isinstance(raw, bytes):
            _, seq, payload = unpack_downlink_frame(raw)
            received_pcm.extend(payload)
            if response_id and not reported_playing:
                reported_playing = True
                await ws.send(
                    json.dumps(
                        {
                            "type": "playback_status",
                            "response_id": response_id,
                            "status": "playing",
                        }
                    )
                )
            continue

        msg = json.loads(raw)
        mtype = msg.get("type")
        if mtype == "tts_start":
            response_id = msg["response_id"]
            print(
                f"[SIM] Receiving AI TTS '{msg.get('text')}' "
                f"({msg.get('total_bytes')} bytes expected)"
            )
            await ws.send(
                json.dumps(
                    {
                        "type": "playback_status",
                        "response_id": response_id,
                        "status": "received",
                    }
                )
            )
        elif mtype == "tts_end":
            print(f"[SIM] Received {len(received_pcm)} PCM bytes for {response_id}")
            await ws.send(
                json.dumps(
                    {
                        "type": "playback_status",
                        "response_id": response_id,
                        "status": "completed",
                    }
                )
            )
        elif mtype == "turn_processed":
            turn_info = msg
        elif mtype == "resume_listening":
            print("[SIM] Server signaled resume_listening -> ready for next turn.")
            break
        elif mtype in ("pipeline_error", "error"):
            raise RuntimeError(f"Server error: {msg}")

    return {
        "response_id": response_id,
        "received_pcm_bytes": len(received_pcm),
        **turn_info,
    }


async def run_simulation(args: argparse.Namespace) -> None:
    http_base = args.server.rstrip("/")
    ws_base = http_base.replace("https://", "wss://").replace("http://", "ws://")

    token = args.token
    if not token:
        token = await register_simulator(
            http_base=http_base,
            device_id=args.device_id,
            device_name=args.device_name,
            username=args.username,
            password=args.password,
        )

    ws_url = f"{ws_base}/ws/device/{args.device_id}"
    headers = {"X-Device-Token": token}
    session_id = f"{args.device_id}-sim-{uuid.uuid4().hex[:6]}"

    is_local = any(h in ws_url for h in ("127.0.0.1", "localhost", "192.168.", "10."))
    ws_kwargs = {"additional_headers": headers}
    if is_local:
        ws_kwargs["proxy"] = None

    print(f"[SIM] Connecting to {ws_url}")
    async with websockets.connect(ws_url, **ws_kwargs) as ws:
        auth_ok = json.loads(await ws.recv())
        print(f"[SIM] Handshake: {auth_ok['type']} ({auth_ok.get('device_name')})")

        await ws.send(
            json.dumps(
                {
                    "type": "heartbeat",
                    "wifi_signal": -45,
                    "battery_level": 99.0,
                    "operating_state": "LISTENING",
                }
            )
        )
        hb_ack = json.loads(await ws.recv())
        print(f"[SIM] Heartbeat ack: {hb_ack['type']}")

        result = await run_voice_turn(
            ws=ws,
            device_id=args.device_id,
            session_id=session_id,
            phrase=args.phrase,
            use_audio=(args.mode == "audio"),
            voice=args.voice,
        )
        print("[SIM] Turn Summary:", json.dumps(result, ensure_ascii=False))

    if args.test_reconnect:
        print("[SIM] Simulating disconnection (waiting 1.5s) then reconnecting...")
        await asyncio.sleep(1.5)
        async with websockets.connect(ws_url, **ws_kwargs) as ws2:
            auth_ok2 = json.loads(await ws2.recv())
            print(f"[SIM] Reconnected cleanly: {auth_ok2['type']}")
            await ws2.send(json.dumps({"type": "heartbeat", "wifi_signal": -46}))
            await ws2.recv()


def main() -> None:
    parser = argparse.ArgumentParser(description="ESP32 Simulator for AI Humanoid Robot V2")
    parser.add_argument("--server", default=os.getenv("ROBOT_SERVER_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--device-id", default="sim-esp32-01")
    parser.add_argument("--device-name", default="Simulated ESP32 Robot")
    parser.add_argument("--token", default=os.getenv("DEVICE_API_TOKEN", ""))
    parser.add_argument("--username", default=os.getenv("ADMIN_USERNAME", "admin"))
    parser.add_argument("--password", default=os.getenv("ADMIN_PASSWORD", "robot-admin-2026"))
    parser.add_argument("--mode", choices=["audio", "text"], default="audio")
    parser.add_argument("--phrase", default="Hello Aura, tell me one fun fact about humanoid robots.")
    parser.add_argument("--voice", default="en-US-AriaNeural")
    parser.add_argument("--test-reconnect", action="store_true")
    args = parser.parse_args()
    asyncio.run(run_simulation(args))


if __name__ == "__main__":
    main()
