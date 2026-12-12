"""Dedicated Text-to-Speech (TTS) service supporting Hindi and English via Edge TTS."""

import logging
import os
import tempfile
import time
from dataclasses import dataclass
from typing import Optional

import edge_tts

from app.config import get_settings
from app.utils.audio_converter import convert_audio_to_pcm16_wav
from app.utils.validators import detect_text_language, normalize_language

logger = logging.getLogger("ai_robot_v2.tts")


@dataclass
class TTSResult:
    pcm_bytes: bytes
    wav_bytes: bytes
    mp3_bytes: bytes
    sample_rate: int
    channels: int
    duration_sec: float
    voice: str
    language: str
    synthesis_time_sec: float


class TTSService:
    """Generates spoken audio in English or Hindi and converts to ESP32-ready PCM."""

    def select_voice(
        self,
        text: str,
        language: Optional[str] = None,
        voice_en: Optional[str] = None,
        voice_hi: Optional[str] = None,
    ) -> tuple[str, str]:
        settings = get_settings()
        detected = detect_text_language(text)
        effective_lang = "hi" if detected == "hi" else normalize_language(language)
        if effective_lang == "hi":
            return (voice_hi or settings.TTS_VOICE_HI), "hi"
        return (voice_en or settings.TTS_VOICE_EN), "en"

    async def synthesize(
        self,
        text: str,
        language: Optional[str] = None,
        voice_en: Optional[str] = None,
        voice_hi: Optional[str] = None,
        speaking_rate: Optional[str] = None,
        target_sample_rate: Optional[int] = None,
    ) -> TTSResult:
        """Synthesize text with Edge TTS and convert MP3 -> 16-bit mono PCM + WAV."""
        if not text or not text.strip():
            raise ValueError("TTS text cannot be empty.")

        settings = get_settings()
        rate = speaking_rate or settings.TTS_SPEAKING_RATE
        sample_rate = target_sample_rate or settings.TTS_OUTPUT_SAMPLE_RATE
        voice, effective_lang = self.select_voice(text, language, voice_en, voice_hi)

        start = time.perf_counter()
        tmp_mp3_fd, tmp_mp3_path = tempfile.mkstemp(suffix=".mp3", prefix="tts_")
        os.close(tmp_mp3_fd)

        try:
            communicate = edge_tts.Communicate(text=text.strip(), voice=voice, rate=rate)
            await communicate.save(tmp_mp3_path)
            with open(tmp_mp3_path, "rb") as f:
                mp3_bytes = f.read()
        except edge_tts.exceptions.NoAudioReceived as exc:
            raise ValueError(
                "TTS provider produced no audio for the supplied text (check for speakable characters)."
            ) from exc
        finally:
            if os.path.exists(tmp_mp3_path):
                try:
                    os.remove(tmp_mp3_path)
                except OSError:
                    pass

        pcm_bytes, wav_bytes, duration_sec = convert_audio_to_pcm16_wav(
            mp3_bytes,
            input_format="mp3",
            target_sample_rate=sample_rate,
        )
        elapsed = round(time.perf_counter() - start, 3)

        return TTSResult(
            pcm_bytes=pcm_bytes,
            wav_bytes=wav_bytes,
            mp3_bytes=mp3_bytes,
            sample_rate=sample_rate,
            channels=1,
            duration_sec=duration_sec,
            voice=voice,
            language=effective_lang,
            synthesis_time_sec=elapsed,
        )


tts_service = TTSService()
