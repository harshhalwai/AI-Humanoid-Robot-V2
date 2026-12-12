"""FFmpeg and pure-Python WAV/PCM audio conversion utilities."""

import io
import os
import shutil
import subprocess
import tempfile
import wave
from typing import Tuple


def get_ffmpeg_executable() -> str:
    """Resolve system ffmpeg or fall back to bundled imageio-ffmpeg binary."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "FFmpeg executable not found. Install ffmpeg or imageio-ffmpeg."
        ) from exc


def pcm_to_wav_bytes(
    pcm_bytes: bytes,
    sample_rate: int = 16000,
    channels: int = 1,
    sample_width: int = 2,
) -> Tuple[bytes, float]:
    """Wrap raw signed little-endian PCM bytes in a standard RIFF WAV container."""
    if len(pcm_bytes) % (channels * sample_width) != 0:
        # Trim trailing partial frame if present
        frame_size = channels * sample_width
        pcm_bytes = pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % frame_size)]

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sample_width)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)

    num_frames = len(pcm_bytes) // (channels * sample_width)
    duration = num_frames / float(sample_rate) if sample_rate > 0 else 0.0
    return buf.getvalue(), round(duration, 3)


def wav_bytes_to_pcm(wav_bytes: bytes) -> Tuple[bytes, int, int, float]:
    """Extract raw PCM, sample rate, channels, and duration from WAV bytes."""
    buf = io.BytesIO(wav_bytes)
    with wave.open(buf, "rb") as wf:
        sample_rate = wf.getframerate()
        channels = wf.getnchannels()
        sample_width = wf.getsampwidth()
        frames = wf.getnframes()
        pcm = wf.readframes(frames)
    if sample_width != 2:
        raise ValueError(f"Expected 16-bit WAV (sampwidth=2), got sampwidth={sample_width}")
    duration = frames / float(sample_rate) if sample_rate > 0 else 0.0
    return pcm, sample_rate, channels, round(duration, 3)


def convert_audio_to_pcm16_wav(
    audio_bytes: bytes,
    input_format: str = "mp3",
    target_sample_rate: int = 16000,
) -> Tuple[bytes, bytes, float]:
    """Convert MP3/WAV/OGG/WebM audio bytes to 16kHz mono pcm_s16le + WAV bytes + duration."""
    if input_format.lower() in ("pcm", "pcm_s16le"):
        wav_bytes, duration = pcm_to_wav_bytes(audio_bytes, sample_rate=target_sample_rate)
        return audio_bytes, wav_bytes, duration

    ffmpeg_exe = get_ffmpeg_executable()
    with tempfile.TemporaryDirectory() as tmpdir:
        in_path = os.path.join(tmpdir, f"input.{input_format.lstrip('.')}")
        out_pcm_path = os.path.join(tmpdir, "output.pcm")
        with open(in_path, "wb") as f:
            f.write(audio_bytes)

        cmd = [
            ffmpeg_exe,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            in_path,
            "-f",
            "s16le",
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(target_sample_rate),
            "-ac",
            "1",
            out_pcm_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg conversion failed: {result.stderr.strip()}")

        with open(out_pcm_path, "rb") as f:
            pcm_bytes = f.read()

    wav_bytes, duration = pcm_to_wav_bytes(pcm_bytes, sample_rate=target_sample_rate)
    return pcm_bytes, wav_bytes, duration
