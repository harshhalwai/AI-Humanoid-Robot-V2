"""Pluggable Speech-to-Text (STT) service supporting English and Hindi."""

import array
import asyncio
import base64
import io
import json
import logging
import math
import time
import wave
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx
from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import get_settings
from app.utils.validators import detect_text_language, normalize_language

logger = logging.getLogger("ai_robot_v2.stt")


class _GeminiTranscriptSchema(BaseModel):
    language: str
    text: str


@dataclass
class STTResult:
    text: str
    language: str  # "en" | "hi"
    provider: str
    duration_sec: float


class BaseSTTProvider(ABC):
    name: str

    @abstractmethod
    async def transcribe(self, wav_bytes: bytes) -> STTResult:
        """Transcribe WAV audio bytes into text + detected language."""


class GeminiSTTProvider(BaseSTTProvider):
    """Uses Gemini multimodal audio understanding for accurate English & Hindi STT."""

    name = "gemini"

    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def transcribe(self, wav_bytes: bytes) -> STTResult:
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured for Gemini STT")

        start = time.perf_counter()

        def _call() -> _GeminiTranscriptSchema:
            client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(timeout=55_000),
            )
            prompt = (
                "Listen carefully to the speech in this audio clip. "
                "The speaker is speaking either English or Hindi (or Hinglish). "
                "Transcribe the exact words spoken. "
                "Set 'language' to 'hi' if the speech is predominantly Hindi, otherwise 'en'. "
                "If the audio contains only silence or unintelligible noise with no speech, return an empty string for text."
            )
            response = client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(data=wav_bytes, mime_type="audio/wav"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                    response_schema=_GeminiTranscriptSchema,
                ),
            )
            raw = response.text or "{}"
            data = json.loads(raw)
            return _GeminiTranscriptSchema(**data)

        parsed = await asyncio.wait_for(asyncio.to_thread(_call), timeout=60.0)
        elapsed = round(time.perf_counter() - start, 3)
        text = parsed.text.strip()
        lang = normalize_language(parsed.language)
        if text and detect_text_language(text) == "hi":
            lang = "hi"
        return STTResult(text=text, language=lang, provider=self.name, duration_sec=elapsed)


class GoogleCloudSTTProvider(BaseSTTProvider):
    """Google Cloud Speech-to-Text REST API v1 provider (optional GOOGLE_STT_API_KEY)."""

    name = "google_cloud"

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    async def transcribe(self, wav_bytes: bytes) -> STTResult:
        if not self.api_key:
            raise RuntimeError("GOOGLE_STT_API_KEY is not configured")

        start = time.perf_counter()
        audio_b64 = base64.b64encode(wav_bytes).decode("ascii")
        url = f"https://speech.googleapis.com/v1/speech:recognize?key={self.api_key}"
        payload = {
            "config": {
                "encoding": "LINEAR16",
                "sampleRateHertz": 16000,
                "languageCode": "en-IN",
                "alternativeLanguageCodes": ["hi-IN", "en-US"],
                "enableAutomaticPunctuation": True,
            },
            "audio": {"content": audio_b64},
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        elapsed = round(time.perf_counter() - start, 3)
        results = data.get("results", [])
        if not results:
            return STTResult(text="", language="en", provider=self.name, duration_sec=elapsed)
        best = results[0]
        transcript = best["alternatives"][0]["transcript"].strip()
        lang_code = best.get("languageCode", "en")
        lang = normalize_language(lang_code)
        if detect_text_language(transcript) == "hi":
            lang = "hi"
        return STTResult(text=transcript, language=lang, provider=self.name, duration_sec=elapsed)


class SpeechRecognitionSTTProvider(BaseSTTProvider):
    """Fallback provider using SpeechRecognition's Google Web Speech endpoint."""

    name = "speech_recognition"

    async def transcribe(self, wav_bytes: bytes) -> STTResult:
        import speech_recognition as sr

        start = time.perf_counter()

        def _call() -> tuple[str, str]:
            recognizer = sr.Recognizer()
            with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
                audio_data = recognizer.record(source)
            try:
                text = recognizer.recognize_google(audio_data, language="en-IN")
                return text, detect_text_language(text)
            except sr.UnknownValueError:
                try:
                    text = recognizer.recognize_google(audio_data, language="hi-IN")
                    return text, "hi"
                except sr.UnknownValueError:
                    return "", "en"

        text, lang = await asyncio.to_thread(_call)
        elapsed = round(time.perf_counter() - start, 3)
        return STTResult(text=text.strip(), language=lang, provider=self.name, duration_sec=elapsed)


class STTService:
    """Routes speech recognition requests to the configured replaceable STT provider."""

    def get_available_providers(self) -> list[str]:
        settings = get_settings()
        available: list[str] = []
        if settings.GEMINI_API_KEY:
            available.append("gemini")
        if settings.GOOGLE_STT_API_KEY:
            available.append("google_cloud")
        available.append("speech_recognition")
        return available

    def _build_provider(self, provider_name: str) -> BaseSTTProvider:
        settings = get_settings()
        choice = provider_name.lower()
        if choice == "auto":
            if settings.GOOGLE_STT_API_KEY:
                choice = "google_cloud"
            else:
                choice = "speech_recognition"

        if choice == "gemini":
            return GeminiSTTProvider(api_key=settings.GEMINI_API_KEY, model=settings.GEMINI_MODEL)
        if choice == "google_cloud":
            return GoogleCloudSTTProvider(api_key=settings.GOOGLE_STT_API_KEY)
        if choice == "speech_recognition":
            return SpeechRecognitionSTTProvider()
        raise ValueError(f"Unsupported STT provider: {provider_name}")

    async def transcribe_wav(self, wav_bytes: bytes, provider_override: str | None = None) -> STTResult:
        # Acoustic silence gate: skip external STT calls on pure silence/dead-mic buffers
        try:
            with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
                frames = wf.readframes(wf.getnframes())
                if frames and wf.getsampwidth() == 2:
                    samples = array.array("h")
                    samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
                    if samples:
                        peak = max(abs(s) for s in samples)
                        rms = math.sqrt(sum(s * s for s in samples) / len(samples))
                        if rms < 25 and peak < 100:
                            logger.info("Silence gate triggered (rms=%.1f, peak=%d); skipping STT.", rms, peak)
                            return STTResult(text="", language="en", provider="silence_gate", duration_sec=0.0)
        except wave.Error:
            pass

        settings = get_settings()
        provider_name = provider_override or settings.STT_PROVIDER
        provider = self._build_provider(provider_name)
        try:
            result = await provider.transcribe(wav_bytes)
            if not result.text and provider_name == "auto" and provider.name != "gemini" and settings.GEMINI_API_KEY:
                logger.info("Primary STT returned empty transcript; retrying with Gemini multimodal STT")
                return await GeminiSTTProvider(api_key=settings.GEMINI_API_KEY, model=settings.GEMINI_MODEL).transcribe(wav_bytes)
            return result
        except Exception as exc:
            logger.warning("Primary STT provider '%s' failed: %s", provider.name, exc)
            if provider_name == "auto" and provider.name != "gemini" and settings.GEMINI_API_KEY:
                logger.info("Falling back to Gemini multimodal STT provider")
                return await GeminiSTTProvider(api_key=settings.GEMINI_API_KEY, model=settings.GEMINI_MODEL).transcribe(wav_bytes)
            raise


stt_service = STTService()
