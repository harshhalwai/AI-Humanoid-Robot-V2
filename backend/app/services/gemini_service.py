"""Dedicated Google Gemini AI service with conversation memory, retries, and deduplication."""

import asyncio
import logging
import re
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Optional

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.message import Message
from app.utils.validators import detect_text_language, normalize_language

logger = logging.getLogger("ai_robot_v2.gemini")


def _sanitize_error_text(err: Exception | str) -> str:
    """Redact any accidental API key or auth token from exception strings before logging/returning."""
    raw = str(err) or type(err).__name__
    raw = re.sub(r"([?&]key=)[^&\s'\"]+", r"\1[REDACTED]", raw, flags=re.IGNORECASE)
    raw = re.sub(r"(AQ\.[A-Za-z0-9_\-]{10,}|AIza[A-Za-z0-9_\-]{10,})", "[REDACTED_KEY]", raw)
    return raw


class GeminiUpstreamError(RuntimeError):
    """Structured error raised when Gemini API fails after retries."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class GeminiReply:
    text: str
    language: str
    model: str
    duration_sec: float
    deduplicated: bool = False


class GeminiService:
    """Manages Google Gemini API requests, conversation context, and retry handling."""

    def __init__(self) -> None:
        self._dedup_cache: OrderedDict[str, GeminiReply] = OrderedDict()
        self._dedup_max_entries = 256

    def _clean_for_speech(self, text: str) -> str:
        """Strip markdown formatting that sounds unnatural in TTS."""
        cleaned = re.sub(r"[*_`#]+", "", text)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    def _get_recent_history(
        self,
        db: Session,
        conversation_id: int,
        limit: int,
        exclude_message_id: Optional[int] = None,
    ) -> list[types.Content]:
        query = (
            db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .order_by(Message.id.desc())
        )
        rows = query.limit(limit + 2).all()
        rows.reverse()

        contents: list[types.Content] = []
        for msg in rows:
            if exclude_message_id is not None and msg.id == exclude_message_id:
                continue
            if not msg.message_text.strip():
                continue
            role = "user" if msg.sender == "USER" else "model"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=msg.message_text)],
                )
            )
        return contents[-limit:]

    async def test_connection(self) -> dict[str, str | bool]:
        """Verify Gemini API key and model reachability."""
        settings = get_settings()
        if not settings.GEMINI_API_KEY:
            return {"ok": False, "model": settings.GEMINI_MODEL, "detail": "GEMINI_API_KEY not configured"}

        def _ping() -> str:
            client = genai.Client(
                api_key=settings.GEMINI_API_KEY,
                http_options=types.HttpOptions(timeout=15_000),
            )
            resp = client.models.generate_content(
                model=settings.GEMINI_MODEL,
                contents="Reply with OK",
            )
            return (resp.text or "").strip()

        try:
            reply = await asyncio.wait_for(asyncio.to_thread(_ping), timeout=18.0)
            return {"ok": True, "model": settings.GEMINI_MODEL, "detail": reply or "Connected"}
        except asyncio.TimeoutError:
            return {"ok": False, "model": settings.GEMINI_MODEL, "detail": "Gemini connection check timed out"}
        except Exception as exc:
            return {"ok": False, "model": settings.GEMINI_MODEL, "detail": _sanitize_error_text(exc)}

    async def generate_reply(
        self,
        db: Session,
        conversation_id: int,
        user_text: str,
        language: str = "en",
        system_prompt: Optional[str] = None,
        request_id: Optional[str] = None,
        exclude_message_id: Optional[int] = None,
    ) -> GeminiReply:
        """Generate a context-aware bilingual response via Gemini with retry & deduplication."""
        if not user_text or not user_text.strip():
            raise ValueError("User message cannot be empty.")

        if request_id and request_id in self._dedup_cache:
            cached = self._dedup_cache[request_id]
            return GeminiReply(
                text=cached.text,
                language=cached.language,
                model=cached.model,
                duration_sec=cached.duration_sec,
                deduplicated=True,
            )

        settings = get_settings()
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set in server environment")

        lang = normalize_language(language)
        if detect_text_language(user_text) == "hi":
            lang = "hi"

        base_prompt = system_prompt or settings.ROBOT_SYSTEM_PROMPT
        lang_instruction = (
            "The user spoke Hindi. Reply naturally in Hindi (Devanagari script)."
            if lang == "hi"
            else "The user spoke English. Reply naturally in English."
        )
        effective_system_prompt = f"{base_prompt}\n\nLanguage instruction: {lang_instruction}"

        history = self._get_recent_history(
            db,
            conversation_id=conversation_id,
            limit=settings.CONVERSATION_HISTORY_LIMIT,
            exclude_message_id=exclude_message_id,
        )
        history.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_text)],
            )
        )

        start = time.perf_counter()
        max_attempts = 3
        last_error: Optional[Exception] = None

        for attempt in range(1, max_attempts + 1):
            try:
                def _call_gemini() -> str:
                    client = genai.Client(
                        api_key=settings.GEMINI_API_KEY,
                        http_options=types.HttpOptions(timeout=25_000),
                    )
                    resp = client.models.generate_content(
                        model=settings.GEMINI_MODEL,
                        contents=history,
                        config=types.GenerateContentConfig(
                            system_instruction=effective_system_prompt,
                            temperature=0.7,
                            max_output_tokens=300,
                        ),
                    )
                    return resp.text or ""

                raw_text = await asyncio.wait_for(asyncio.to_thread(_call_gemini), timeout=28.0)
                cleaned = self._clean_for_speech(raw_text)
                if not cleaned:
                    cleaned = (
                        "मुझे क्षमा करें, मैं अभी उत्तर नहीं दे सकी।"
                        if lang == "hi"
                        else "I am sorry, I could not formulate a response right now."
                    )

                reply_lang = detect_text_language(cleaned) if lang == "hi" else normalize_language(lang)
                duration = round(time.perf_counter() - start, 3)
                result = GeminiReply(
                    text=cleaned,
                    language=reply_lang,
                    model=settings.GEMINI_MODEL,
                    duration_sec=duration,
                )

                if request_id:
                    self._dedup_cache[request_id] = result
                    if len(self._dedup_cache) > self._dedup_max_entries:
                        self._dedup_cache.popitem(last=False)
                return result

            except genai_errors.APIError as exc:
                last_error = exc
                status_code = getattr(exc, "code", None)
                safe_msg = _sanitize_error_text(exc)
                logger.warning(
                    "Gemini APIError (attempt %d/%d, code=%s): %s",
                    attempt,
                    max_attempts,
                    status_code,
                    safe_msg,
                )
                # Retry only on rate limit (429) or transient server errors (5xx)
                if status_code in (429, 500, 502, 503, 504) and attempt < max_attempts:
                    await asyncio.sleep(1.5 * attempt)
                    continue
                mapped_status = 429 if status_code == 429 else (502 if (status_code or 500) >= 500 else 400)
                raise GeminiUpstreamError(
                    f"Gemini API error (status={status_code}): {safe_msg}",
                    status_code=mapped_status,
                ) from exc
            except (asyncio.TimeoutError, TimeoutError) as exc:
                last_error = exc
                logger.warning("Gemini request timed out (attempt %d/%d)", attempt, max_attempts)
                if attempt < max_attempts:
                    await asyncio.sleep(1.0 * attempt)
                    continue
                raise GeminiUpstreamError("Gemini API request timed out.", status_code=504) from exc
            except Exception as exc:
                last_error = exc
                safe_msg = _sanitize_error_text(exc)
                logger.warning("Gemini request failed (attempt %d/%d): %s", attempt, max_attempts, safe_msg)
                if attempt < max_attempts:
                    await asyncio.sleep(1.0 * attempt)
                    continue
                raise GeminiUpstreamError(f"Gemini request failed: {safe_msg}", status_code=502) from exc

        raise GeminiUpstreamError(
            f"Gemini generation failed after {max_attempts} attempts: {_sanitize_error_text(last_error or 'unknown')}"
        )


gemini_service = GeminiService()
