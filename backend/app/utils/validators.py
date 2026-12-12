"""Binary audio protocol packing/unpacking and format validation utilities."""

import struct
import zlib
from dataclasses import dataclass
from typing import Tuple

AUDIO_FRAME_MAGIC = b"AR"
AUDIO_FRAME_VERSION = 1
AUDIO_DIR_UPLINK = 1    # Device mic -> Server
AUDIO_DIR_DOWNLINK = 2  # Server TTS -> Device speaker
AUDIO_HEADER_FORMAT = "<2sBBIII"  # magic(2), ver(1), dir(1), stream_hash(4), seq(4), length(4)
AUDIO_HEADER_SIZE = struct.calcsize(AUDIO_HEADER_FORMAT)  # 16 bytes


@dataclass
class BinaryAudioFrame:
    version: int
    direction: int
    stream_hash: int
    seq: int
    payload: bytes


def compute_stream_hash(stream_id: str) -> int:
    """Compute deterministic unsigned 32-bit CRC32 hash for stream correlation."""
    return zlib.crc32(stream_id.encode("utf-8")) & 0xFFFFFFFF


def pack_binary_audio_frame(
    direction: int,
    stream_id: str,
    seq: int,
    payload: bytes,
) -> bytes:
    """Pack a 16-byte header + raw PCM payload into a binary WebSocket frame."""
    stream_hash = compute_stream_hash(stream_id)
    header = struct.pack(
        AUDIO_HEADER_FORMAT,
        AUDIO_FRAME_MAGIC,
        AUDIO_FRAME_VERSION,
        direction,
        stream_hash,
        seq,
        len(payload),
    )
    return header + payload


def parse_binary_audio_frame(data: bytes) -> BinaryAudioFrame:
    """Validate and unpack an incoming binary WebSocket audio frame."""
    if len(data) < AUDIO_HEADER_SIZE:
        raise ValueError(f"Binary audio frame too short: {len(data)} bytes")

    magic, version, direction, stream_hash, seq, length = struct.unpack(
        AUDIO_HEADER_FORMAT, data[:AUDIO_HEADER_SIZE]
    )
    if magic != AUDIO_FRAME_MAGIC:
        raise ValueError(f"Invalid audio frame magic bytes: {magic!r}")
    if version != AUDIO_FRAME_VERSION:
        raise ValueError(f"Unsupported audio frame version: {version}")
    if direction not in (AUDIO_DIR_UPLINK, AUDIO_DIR_DOWNLINK):
        raise ValueError(f"Invalid audio frame direction: {direction}")

    payload = data[AUDIO_HEADER_SIZE:]
    if len(payload) != length:
        raise ValueError(f"Audio payload length mismatch: header={length}, actual={len(payload)}")

    return BinaryAudioFrame(
        version=version,
        direction=direction,
        stream_hash=stream_hash,
        seq=seq,
        payload=payload,
    )


def validate_pcm_parameters(sample_rate: int, bit_depth: int, channels: int) -> Tuple[int, int, int]:
    """Validate incoming PCM stream metadata."""
    if sample_rate not in (8000, 16000, 22050, 24000, 32000, 44100, 48000):
        raise ValueError(f"Unsupported sample rate: {sample_rate}")
    if bit_depth not in (16,):
        raise ValueError(f"Unsupported bit depth: {bit_depth} (only 16-bit PCM supported)")
    if channels not in (1, 2):
        raise ValueError(f"Unsupported channel count: {channels}")
    return sample_rate, bit_depth, channels


def normalize_language(lang: str | None) -> str:
    """Normalize language code to 'hi' or 'en'."""
    if not lang:
        return "en"
    cleaned = lang.strip().lower()
    if cleaned.startswith("hi") or "hindi" in cleaned:
        return "hi"
    return "en"


def detect_text_language(text: str) -> str:
    """Detect Hindi (Devanagari script) vs English from text content."""
    for ch in text:
        if "\u0900" <= ch <= "\u097f":
            return "hi"
    return "en"
