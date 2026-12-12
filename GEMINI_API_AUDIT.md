# Gemini API Integration Technical Audit — AI Humanoid Robot V2

**Audit Date:** 2026-12-13  
**Project Directory:** `AI-HUMANOID-ROBOT-V2/`  
**Final Status:** **VERIFIED** *(with simulated/fault-injected edge cases explicitly labeled for 429/503/timeout and physical ESP32 delivery verified via the ESP32 WebSocket simulator)*

---

## 1. SDK and Model Information

| Property | Verified Value | Evidence / Source |
| :--- | :--- | :--- |
| **Python SDK Package** | `google-genai` (`3.9.0`, official Google Gen AI Python SDK) | `backend/requirements.txt` (`google-genai>=1.0.0`), `pip show google-genai` |
| **SDK Imports** | `from google import genai`, `from google.genai import errors as genai_errors`, `from google.genai import types` | `backend/app/services/gemini_service.py`, `stt_service.py` |
| **API Methods Used** | `client.models.generate_content(...)` (text + multimodal audio), `client.models.list()` (verified) | `gemini_service.py` L83, L156; `stt_service.py` L69 |
| **Configured Model** | `gemini-3.5-flash-lite` | `backend/app/config.py` L29, `backend/.env` |
| **Model Availability** | Confirmed present in `client.models.list()` (`generateContent` supported, 27 available models returned) | Live `GET /v1/models` 200 OK |
| **Primary & Fallback Callsites** | 1. `GeminiService` (`gemini_service.py`) — AI Brain & health check<br/>2. `GeminiSTTProvider` (`stt_service.py`) — Multimodal STT (`provider="gemini"` or `auto` fallback)<br/>3. `POST /api/settings/test-gemini` (`settings.py`) — Dashboard health test | Full codebase grep |

---

## 2. API Authentication Result

- **Key Loading:** Loaded via `pydantic-settings` (`Settings.GEMINI_API_KEY`) from `backend/.env` (`KEY_LOADED_FROM_ENV_FILE: True`, 53 chars). Never hardcoded in source or frontend.
- **Live Authentication Ping (`GeminiService.test_connection()`):** Returned `{'ok': True, 'model': 'gemini-3.5-flash-lite', 'detail': 'OK'}` via `POST https://generativelanguage.googleapis.com/v1/models/gemini-3.5-flash-lite:generateContent` (`HTTP/1.1 200 OK`).
- **Missing-Key Handling:** When `GEMINI_API_KEY=""`, `test_connection()` returns `{'ok': False, 'detail': 'GEMINI_API_KEY not configured'}` and `generate_reply()` immediately raises `RuntimeError("GEMINI_API_KEY is not set in server environment")`.
- **Invalid-Key Handling:** When `GEMINI_API_KEY` is invalid, Gemini returns `HTTP 400 INVALID_ARGUMENT (API_KEY_INVALID)`. `GeminiService` detects `status_code=400`, fails fast on Attempt 1 (`0.14s`) without retrying, and raises `GeminiUpstreamError(status_code=400)`.

---

## 3. Real API Request & Pipeline Results

All live prompt tests below ran against `https://generativelanguage.googleapis.com/v1/models/gemini-3.5-flash-lite:generateContent` with the configured `.env` key:

| Test Case | Execution Type | Expected Result | Actual Result | Latency | Status |
| :--- | :--- | :--- | :--- | :---: | :---: |
| **Authentication Ping** | Live API | `200 OK` returning `OK` | `{'ok': True, 'model': 'gemini-3.5-flash-lite', 'detail': 'OK'}` | `< 0.6s` | **PASS** |
| **English Question** | Live API | Concise English reply | `"An I2S microphone converts acoustic sound waves into digital audio signals using the I2S interface for microcontrollers."` | `0.562s` | **PASS** |
| **Hindi Question** | Live API | Devanagari Hindi reply (`lang=hi`) | `"रोबोटिक्स विज्ञान और इंजीनियरिंग की वह शाखा है जो रोबोट्स को डिजाइन, निर्माण और संचालित करना सिखाती है।"` | `0.480s` | **PASS** |
| **Hinglish Question** | Live API | Understands Hinglish & replies cleanly | `"Today's weather is pretty pleasant, and the future of robotics is set to seamlessly blend AI into our everyday lives."` | `0.484s` | **PASS** |
| **Long Question (~1,500 chars)** | Live API | Concise 1-sentence summary | `"Humanoid robots integrate advanced technologies like sensors and AI to interact naturally with people."` | `0.484s` | **PASS** |
| **Empty Input (`"   "`)** | Local Guard | Rejected before API call (`ValueError`) | Raised `ValueError("User message cannot be empty.")` | `< 0.001s` | **PASS** |
| **Missing API Key** | Local Guard | Graceful error (`ok=False` / `RuntimeError`) | Ping `ok=False`; `generate_reply` raised `RuntimeError` | `< 0.001s` | **PASS** |
| **Invalid API Key** | Live API | Fails fast (`400`) without wasting retries | 1 attempt (`0.14s`), `GeminiUpstreamError(status_code=400)` | `0.140s` | **PASS** |
| **Rate-Limit (`429`)** | Fault Injection *(Mocked 429)* | Retries 3 times w/ backoff, raises `status_code=429` | Executed 3 attempts, raised `GeminiUpstreamError(status_code=429)` | `4.5s` | **PASS** *(Fault-Injected)* |
| **Server-Side Error (`503`)** | Fault Injection *(Mocked 503)* | Retries 3 times w/ backoff, raises `status_code=502` | Executed 3 attempts, raised `GeminiUpstreamError(status_code=502)` | `4.5s` | **PASS** *(Fault-Injected)* |
| **Network Timeout** | Fault Injection *(Mocked Timeout)* | Retries 3 times, logs reason, raises `504` | Logged timeout across 3 attempts, raised `GeminiUpstreamError(status_code=504)` | `3.0s` | **PASS** *(Fault-Injected)* |
| **Consecutive Turn 1 (Memory Store)** | Live E2E (WS -> Gemini -> TTS -> Sim) | Reply stored, TTS PCM delivered | `tts_ready=3.558s`, `total=12.062s`, `364,032` PCM bytes delivered | `3.558s` (TTS ready) | **PASS** *(Simulator)* |
| **Consecutive Turn 2 (Context Recall)** | Live E2E (WS -> Gemini -> TTS -> Sim) | Recalls `"Atlas"` from Turn 1 | `"You told me your favorite robot name is Atlas."` (`112,128` PCM bytes) | `2.121s` (TTS ready) | **PASS** *(Simulator)* |
| **Consecutive Turn 3 (Hindi Switch)** | Live E2E (WS -> Gemini -> TTS -> Sim) | Switches to Hindi & streams `hi-IN-SwaraNeural` PCM | `"हाँ, मैं आपको बहुत अच्छे से सुन सकती हूँ..."` (`294,144` PCM bytes) | `2.019s` (TTS ready) | **PASS** *(Simulator)* |

> **Note on Physical ESP32 Delivery:** End-to-end audio delivery (WebSocket `tts_start` -> binary `pcm_s16le` chunks -> `tts_end` -> `playback_status: completed` -> `resume_listening`) was verified live against the Python ESP32 Simulator (`esp32_simulator.py`) and FastAPI `TestClient`. Physical MAX98357A speaker playback on real ESP32 hardware remains **BLOCKED** until hardware is connected.

---

## 4. Response Latency & Pipeline Flow

- **Gemini Text Generation Latency:** `0.480s – 0.562s` (single turn, `gemini-3.5-flash-lite`).
- **Gemini Multimodal Audio STT Latency (observed earlier when `STT_PROVIDER=gemini`):** `~41.8s` for a short WAV clip; therefore `STT_PROVIDER=auto` routes fast speech recognition (`~0.73s`) first and reserves Gemini STT as automatic fallback or explicit Settings override.
- **Full Conversation + TTS + Paced Downlink Delivery:** `tts_ready` in `2.02s – 3.56s`, with binary `pcm_s16le` frames (`16 kHz`, 16-bit mono) paced at `40ms`/chunk to protect ESP32 SRAM.
- **Conversation & Audio Delivery Trace:**
  1. `conversation_service.py` calls `gemini_service.generate_reply(...)` with up to `12` prior DB messages (`CONVERSATION_HISTORY_LIMIT`).
  2. AI reply is saved in `messages` (`sender="AI"`, `audio_status="PENDING"` -> `"GENERATED"` -> `"SENT"` -> `"PLAYED"`).
  3. `tts_service.synthesize(...)` synthesizes Edge TTS MP3 -> FFmpeg 16 kHz mono PCM.
  4. `ws_manager` sends `tts_start`, 2048-byte binary frames (`direction=2`), and `tts_end` to the connected device socket.

---

## 5. Error Handling, Timeout, Retry & Quota Assessment

During this audit, **four concrete weaknesses** were identified in the original code and **fixed immediately**:

1. **Missing SDK HTTP Timeout (`gemini_service.py`, `stt_service.py`):** `asyncio.wait_for` alone leaves underlying synchronous `httpx2` threads alive after cancellation. Added `http_options=types.HttpOptions(timeout=25_000)` (`15_000` for ping, `55_000` for audio STT) alongside `asyncio.wait_for`.
2. **Blank Timeout Log Messages & Non-Retryable 4xx Check (`gemini_service.py`):** `str(TimeoutError())` logged an empty string; added explicit `(asyncio.TimeoutError, TimeoutError)` handler logging clear timeout messages and returning `GeminiUpstreamError(status_code=504)`. Also confirmed `400/401/403/404` fail immediately without pointless retries, while `429/500/502/503/504` retry up to 3 times with backoff (`1.5s`, `3.0s`).
3. **Unhandled Upstream Errors on HTTP Upload (`audio.py`):** `POST /api/audio/upload` previously only caught `ValueError`, letting `GeminiUpstreamError` hit the `500` handler. Added `except GeminiUpstreamError` to return `429`, `502`, or `504` accurately.
4. **Error-String Key Redaction (`gemini_service.py`):** Added `_sanitize_error_text()` to redact any `key=...`, `AQ.*`, or `AIza*` patterns before logging or returning error strings.

---

## 6. Security Findings

- **Frontend Code & Build (`frontend/src`, `frontend/dist`):** Zero API keys or references to `GEMINI_API_KEY` present in client source or compiled JS bundles.
- **Database (`backend/robot_v2.db`):** Scanned all tables (`alembic_version`, `devices`, `conversations`, `messages`, `audio_records`, `system_logs`, `system_settings`) after live runs — **0** key leaks found.
- **API Responses:** `GET /api/settings` exposes only `gemini_model` and boolean `gemini_configured`; `GET /api/health` exposes only boolean `gemini_configured`.
- **Git History:** Workspace is not currently initialized as a `.git` repository (`fatal: not a git repository`); `.gitignore` is configured to ignore `.env` and `*.db` prior to `git init`.
- **Test Fixture Cleanup:** Replaced `"AIzaInvalidTestKey000000000"` in `tests/test_qa_comprehensive.py` with `"INVALID_TEST_API_KEY_0000"` to avoid false-positive secret-scanner alerts.

---

## 7. Files Modified During This Audit

1. `backend/app/services/gemini_service.py` — Added `HttpOptions` timeouts, `_sanitize_error_text()`, `GeminiUpstreamError`, explicit `TimeoutError` handling, and clean 4xx vs 429/5xx retry logic.
2. `backend/app/services/stt_service.py` — Added `HttpOptions(timeout=55_000)` and `asyncio.wait_for` timeout guard on `GeminiSTTProvider.transcribe()`.
3. `backend/app/api/routes/audio.py` — Mapped `GeminiUpstreamError` to proper `429`/`502`/`504` HTTP responses.
4. `tests/test_qa_comprehensive.py` — Replaced dummy key string pattern to keep secret scanners clean.
5. `GEMINI_API_AUDIT.md` — Created this audit report.

---

## 8. Final Audit Verdict

**Status: VERIFIED**

The `google-genai` (`3.9.0`) SDK integration with `gemini-3.5-flash-lite` is genuinely wired end-to-end, authenticated strictly via environment configuration, tested live across English, Hindi, Hinglish, long prompts, and multi-turn conversation memory, verified through Edge TTS + FFmpeg + WebSocket binary audio delivery to the ESP32 simulator, hardened with HTTP/async timeouts, retries, and error redaction, and confirmed free of secret leaks across frontend, logs, and database records.
