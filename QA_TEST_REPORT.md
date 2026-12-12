# AI Humanoid Robot V2 — Comprehensive QA Test Report

**Audit Date:** 2026-12-13  
**Auditor Role:** Senior QA Automation Engineer, Full-Stack Tester & IoT System Auditor  
**Project Directory:** `AI-HUMANOID-ROBOT-V2/`

---

## 1. Project Overview

AI Humanoid Robot V2 is a cloud-connected voice assistant and telemetry ecosystem consisting of a FastAPI + WebSockets + PostgreSQL/SQLite backend, a Google Gemini + Edge TTS + FFmpeg bilingual (English/Hindi) speech pipeline, a React + Vite + Tailwind CSS + Recharts SaaS monitoring dashboard, ESP32 DevKit V1 + INMP441 + MAX98357A firmware, Arduino UNO R3 4-servo motion firmware, and a Python ESP32 WebSocket simulator.

---

## 2. Project Architecture Inspected

- **Edge Layer:** `firmware/esp32_brain/esp32_brain.ino` (`I2S_NUM_0` RX + `I2S_NUM_1` TX + UART2) and `firmware/arduino_motion/arduino_motion.ino` (`SoftwareSerial` + `Servo.h`).
- **Simulator Layer:** `simulator/esp32_simulator.py` (`device_type="simulator"`, binary PCM uplink/downlink, heartbeat, reconnect).
- **Backend API & Pipeline:** FastAPI application (`app/main.py`) with modular routes (`/api/health`, `/api/auth`, `/api/devices`, `/api/conversations`, `/api/audio`, `/api/dashboard`, `/api/settings`, `/ws/device/{device_id}`, `/ws/dashboard`), SQLAlchemy 2.0 ORM, Alembic migrations, HMAC-SHA256 device/dashboard auth, sliding-window rate limiter, STT/Gemini/TTS/Audio services.
- **Frontend SPA:** React 18 + Vite + Tailwind CSS + Recharts + Lucide React with `ThemeContext`, `AuthContext`, `RobotContext`, and 9 pages (`Login`, `Dashboard`, `Devices`, `DeviceDetail`, `LiveConsole`, `Conversations`, `AudioLogs`, `Analytics`, `Settings`).
- **Deployment Layer:** `render.yaml` Blueprint, `backend/Dockerfile`, `backend/.env.example`, `frontend/.env.example`.

---

## 3. Files Inspected

- **Backend:** `app/main.py`, `app/config.py`, `app/database.py`, `app/dependencies.py`, `app/api/routes/{auth,devices,conversations,audio,dashboard,settings,ws}.py`, `app/core/{security,logging,websocket_manager}.py`, `app/models/{device,conversation,message,audio,system_log}.py`, `app/schemas/{device,conversation,websocket}.py`, `app/services/{stt,gemini,tts,audio,conversation,settings}_service.py`, `app/utils/{audio_converter,validators}.py`, `alembic/env.py`, `alembic/versions/0001_initial_schema.py`, `Dockerfile`, `requirements.txt`, `.env.example`.
- **Frontend:** `package.json`, `vite.config.js`, `tailwind.config.js`, `index.html`, `src/App.jsx`, `src/services/{api,wsClient}.js`, `src/context/{AuthContext,RobotContext,ThemeContext}.jsx`, `src/components/{AudioMonitorCard,DeviceCard,HeroBanner,KpiCards,Layout,LiveActivityFeed,RegisterDeviceModal}.jsx`, `src/pages/{AnalyticsPage,AudioLogsPage,ConversationsPage,DashboardPage,DeviceDetailPage,DevicesPage,LiveConsolePage,LoginPage,SettingsPage}.jsx`.
- **Firmware & Docs & Infra:** `firmware/esp32_brain/{esp32_brain.ino,config.h}`, `firmware/arduino_motion/arduino_motion.ino`, `simulator/esp32_simulator.py`, `render.yaml`, `README.md`, `README_SERVER.md`, `README_HARDWARE.md`.

---

## 4–7. Test Execution Summary & Matrix

| Category | Executed | PASS | FAIL | BLOCKED | NOT TESTED |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Backend Unit & API Integration (`pytest`) | 14 | 14 | 0 | 0 | 0 |
| Frontend Component Unit Tests (`Vitest`) | 4 | 4 | 0 | 0 | 0 |
| Real Browser E2E & Responsive (`Playwright Chromium`) | 3 | 3 | 0 | 0 | 0 |
| Simulator & Load/Timing Benchmarks (`Python CLI`) | 6 | 6 | 0 | 0 | 0 |
| Physical Hardware / Compiler / Cloud Infra | 0 | 0 | 0 | 4 | 1 |
| **Total Tracked Test Cases** | **27** | **27** | **0** | **4** | **1** |

*(Note: 4 tests requiring external tools/hardware unavailable in this host environment are strictly marked `BLOCKED`, and Firefox browser testing is marked `NOT TESTED` because only Chromium was installed.)*

### Detailed Test Matrix

| TEST ID | TEST NAME | CATEGORY | EXPECTED RESULT | ACTUAL RESULT | STATUS | EVIDENCE |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `BE-01` | Health Check Endpoint (`GET /api/health`) | Integration | Returns 200 with `status: ok`, `database: connected` | Returned 200 OK with DB & Gemini flags | **PASS** | `pytest::test_health_endpoint` |
| `BE-02` | Dashboard Auth & Route Protection | Integration | Unauth returns 401; valid login returns JWT-like HMAC token | 401 on `/api/devices`; 200 on `/api/auth/me` | **PASS** | `pytest::test_dashboard_auth_and_protection` |
| `BE-03` | Device Register, Token Hashing, Heartbeat & Disconnect | Integration | 201 Created, token hash hidden, invalid HB 401, valid HB ONLINE, disconnect OFFLINE | All assertions passed; raw hash never returned | **PASS** | `pytest::test_device_registration_auth_heartbeat_disconnect` |
| `BE-04` | HTTP Status Codes & Input Validation (`200/201/400/401/404/409/413/422`) | Integration | Duplicate register returns 409; `rotate_token` returns 200; invalid inputs 400/413/422; missing 404 | All status codes verified cleanly with zero 500s | **PASS** | `pytest::test_http_status_codes_and_validation` |
| `SEC-01` | Expired Token, SQLi Search, Rate Limiter `429` & Audio TTL Cleanup | Unit + Integration | Expired token rejected (401); limiter raises 429; SQLi parameterized safely; expired audio file removed from disk | All security & DB cleanup checks passed | **PASS** | `pytest::test_security_expired_token_sqli_rate_limiter_and_db_cleanup` |
| `AUD-01` | Binary Audio Frame Pack/Unpack & Magic Validation | Unit | Packs 16B header + PCM; rejects invalid magic bytes | Roundtrip exact; invalid magic raised `ValueError` | **PASS** | `pytest::test_binary_audio_protocol_roundtrip` |
| `TTS-01` | Edge TTS English & Hindi Synthesis + FFmpeg PCM Conversion | Integration | Generates valid 16kHz PCM + RIFF WAV for EN & HI | Both EN (`en-US-AriaNeural`) and HI (`hi-IN-SwaraNeural`) passed | **PASS** | `pytest::test_tts_english_and_hindi_generation` |
| `TTS-02` | TTS & Gemini Empty/Special-Char/Zero-Width Edge Cases | Unit + Integration | Rejects empty input (`ValueError`); handles Hinglish & special chars; cleans temp MP3s | All edge cases handled cleanly | **PASS** | `pytest::test_gemini_and_tts_edge_cases` |
| `GEM-01` | Live Gemini Context Recall, Deduplication, Hindi, Hinglish & Bad/Missing Key | Live Integration | Recalls context ("emerald green"), deduplicates same `request_id`, replies in Hindi, handles invalid/missing keys (`ok: False`) | All assertions passed live against `gemini-3.5-flash-lite` | **PASS** | `pytest::test_gemini_live_bilingual_context_and_error_handling` |
| `STT-01` | Live Gemini STT + HTTP `/api/audio/upload` + Audio Download | Live Integration | WAV upload transcribed, Gemini replied, Edge TTS generated, WAV downloadable | 200 OK on upload + valid RIFF WAV download | **PASS** | `pytest::test_live_gemini_stt_and_http_audio_upload` |
| `STT-02` | Hindi Speech Recognition & Acoustic Silence Gate | Live Integration | Hindi WAV recognized (`language == "hi"`); 1s silence blocked by RMS/peak gate (`422`) | Silence gate skipped external STT in <5ms; HI STT passed | **PASS** | `pytest::test_stt_hindi_and_silence` |
| `WS-01` | Device + Dashboard WebSocket End-to-End Voice & Playback Loop | Live Integration | Binary uplink -> STT -> Gemini -> TTS downlink -> `playback_status: completed` -> 7 dashboard WS events | All 7 dashboard events + DB conversations & metrics verified | **PASS** | `pytest::test_websocket_end_to_end_and_dashboard_metrics` |
| `WS-02` | WS Auth Rejection, Malformed JSON, Duplicate/Missing Seq, Supersede & 5-Device Load | Integration | Bad token rejected pre-accept; malformed JSON returns error; duplicate seq acked without audio duplication; supersede keeps device ONLINE; 5 concurrent devices < 10s | All assertions passed | **PASS** | `pytest::test_websocket_security_malformed_duplicate_seq_and_multi_device` |
| `DEP-01` | Render Deployment Config & Secret Hygiene Audit | Static Check | `render.yaml`, `Dockerfile`, `.env.example` free of localhost/secrets | Verified clean | **PASS** | `pytest::test_deployment_configs_have_no_hardcoded_localhost_or_secrets` |
| `FE-U1` | ThemeContext Dark/Light Persistence (`localStorage`) | Unit (Vitest) | Toggles `dark` class on `<html>` and saves in `localStorage` | Passed in 102ms suite | **PASS** | `components.test.jsx` |
| `FE-U2` | KPI Cards Dynamic Data Rendering | Unit (Vitest) | Displays dynamic device/question/uptime metrics | Passed | **PASS** | `components.test.jsx` |
| `FE-U3` | Simulator vs ESP32 Hardware Badge Distinction | Unit (Vitest) | Distinct `SIMULATOR` and `ESP32` badges rendered | Passed | **PASS** | `components.test.jsx` |
| `FE-U4` | LiveActivityFeed Search, Filters & Pagination | Unit (Vitest) | Filters by search text, `log_level`, `event_type`, paginates | Passed | **PASS** | `components.test.jsx` |
| `FE-B1` | Chromium Login, Invalid Auth, All 7 Routes, Back/Forward, Reload, Modals, Gemini Test, Logout | Browser E2E (Playwright) | 0 console errors, 0 page errors, 0 failed API calls during authenticated flow; all routes & controls functional | Passed (5.0s) | **PASS** | `e2e/dashboard.spec.js` |
| `FE-B2` | Responsive Layout Across 7 Viewports (`1920x1080` down to `360x800`) | Browser E2E (Playwright) | Zero horizontal overflow (`scrollWidth <= clientWidth`), mobile drawer opens/closes cleanly | Passed across all 7 viewports (2.6s) | **PASS** | `e2e/dashboard.spec.js` |
| `FE-B3` | Live WebSocket Console Updates Without Page Refresh & Simulator Labeling | Browser E2E (Playwright) | `/console` displays `USER INPUT`, `Playback: PLAYED`, and `SIMULATOR` badge live without refresh | Passed (10.7s) | **PASS** | `e2e/dashboard.spec.js` |
| `SIM-01` | Python Simulator Spoken English Audio + Disconnection/Reconnection | Simulator CLI | Transmits 116 binary frames (147,456 B), receives 417,024 B PCM, reconnects cleanly | Passed | **PASS** | `esp32_simulator.py --mode audio --test-reconnect` |
| `SIM-02` | Python Simulator Hindi Conversation (`नमस्ते, आप कैसे हैं?`) | Simulator CLI | Gemini responds in Hindi, `hi-IN-SwaraNeural` streams 314,880 B PCM | Passed | **PASS** | `esp32_simulator.py --mode text` |
| `PERF-01` | Controlled WebSocket Load Test (1, 2, 5, 10 Concurrent Devices) | Load Benchmark | 0 errors across 1–10 devices; API overview latency < 20ms | 10 devices: `308.6ms` connect+HB, `9.9ms` overview API, `0` errors, `4.63 MB` WS process RSS reported | **PASS** | Live Uvicorn benchmark (`task-306`) |
| `PERF-02` | End-to-End Voice Turn Timing Breakdown (After Optimization) | Performance Benchmark | Sub-5s server processing + paced downlink stream | `upload=0.037s`, `server_pipeline=3.297s`, `downlink_stream=4.834s`, `total=8.185s` | **PASS** | Live Uvicorn benchmark (`task-325`) |
| `FE-B4` | Vite Production Bundle Build (`npm run build`) | Build Verification | Builds clean `dist/` bundle with zero errors | Built in 5.47s (`index.html`, CSS, JS) | **PASS** | `vite build` (`task-331`) |
| `DB-01` | Alembic Initial Migration (`alembic upgrade head`) | Migration Check | Creates all 6 tables cleanly | Applied `0001_initial_schema` cleanly on SQLite | **PASS** | `alembic upgrade head` |
| `FW-01` | Arduino CLI Compilation of `esp32_brain.ino` & `arduino_motion.ino` | Firmware Compile | Compiles cleanly for DOIT ESP32 DevKit V1 & Arduino UNO R3 | `arduino-cli` not installed on host OS; deep static code audit completed | **BLOCKED** | Tool unavailable on host |
| `HW-01` | Physical INMP441 + MAX98357A + ESP32 + UNO Hardware Voice Loop | Physical Hardware | Physical mic capture, speaker playback & servo motion | No physical ESP32/UNO hardware attached to test host | **BLOCKED** | Hardware unavailable |
| `DB-02` | Live PostgreSQL Server Execution (`psql`) | External DB | Execute migrations & queries against PostgreSQL 15/16 server | Local `psql`/PostgreSQL server not installed; SQLAlchemy PostgreSQL URL normalization & pool config verified | **BLOCKED** | PostgreSQL server not installed locally |
| `DEP-02` | Live Render Cloud Deployment & Docker Build | Cloud Infra | Build Dockerfile & deploy live Render services | `docker` not installed locally & live Render deployment not authorized | **BLOCKED** | Docker/Render unavailable |
| `FE-B5` | Firefox Cross-Browser Execution | Browser E2E | Run Playwright suite on Firefox | Only Chromium headless shell installed | **NOT TESTED** | Chromium-only setup |

---

## 8 & 9. Bugs Identified and Fixed

| ID | Severity | Area | Bug Description | Root-Cause Fix Applied & Verified |
| :--- | :--- | :--- | :--- | :--- |
| `BUG-01` | **CRITICAL** | WebSocket (`ws.py`) | Rapid reconnection (superseding socket) ran the old socket's `finally:` block and marked the device `OFFLINE` in DB even though the new socket was `ONLINE`. | Guarded `finally:` offline transition with `if not ws_manager.is_device_connected(device_id):`. Verified in `WS-02`. |
| `BUG-02` | **CRITICAL** | Voice Pipeline (`stt_service.py`) | Pure digital silence sent to Gemini multimodal STT caused external API hallucination (`अट्ठारह सौ पचपन`) and 45s delay. | Added pure-stdlib `array('h')` RMS & peak acoustic silence gate before STT calls (`<5ms` early exit). Verified in `STT-02`. |
| `BUG-03` | **HIGH** | Voice Latency (`stt_service.py`) | `STT_PROVIDER=auto` defaulted to Gemini inline audio (~41.8s per clip) instead of fast speech recognition (~0.73s). | Updated `auto` mode to prefer `GoogleCloudSTT` (if keyed) or `SpeechRecognition` (`~0.7s`) with automatic `GeminiSTT` fallback; dropped `server_pipeline_s` from `43.52s` to `3.30s` (13.2x faster). Verified in `PERF-02`. |
| `BUG-04` | **HIGH** | WebSocket Auth (`ws.py`) | `ws_manager.connect_device()` called `websocket.accept()` *before* validating a provided header/query token, allowing unauthenticated sockets to complete HTTP 101 handshake briefly. | Validated header/query tokens *before* `websocket.accept()` and registered fallback JSON-auth sockets only after verification. Verified in `WS-02`. |
| `BUG-05` | **HIGH** | WebSocket Audio (`ws.py`) | Binary uplink handler did not detect duplicate sequence numbers or track missing sequence gaps, and used static `TTS_OUTPUT_SAMPLE_RATE` for max buffer size. | Added `received_seqs` deduplication (`status: "duplicate"`), `missing_seqs` gap logging, 64 KB frame cap, and per-stream dynamic `max_buffer_bytes`. Verified in `WS-02`. |
| `BUG-06` | **HIGH** | ESP32 Firmware (`esp32_brain.ino`) | `i2s_write(..., portMAX_DELAY)` ran inside `onWebSocketEvent`, risking blocking `webSocket.loop()` and tripping watchdog on multi-second TTS streams. | Upgraded downlink audio to a 32 KB non-blocking circular ring buffer + dedicated FreeRTOS `speakerPlaybackTask` pinned to Core 0, paired with `WS_DOWNLINK_PACING_SEC=0.04` on server. Verified via static audit; compile `BLOCKED` (`arduino-cli` absent). |
| `BUG-07` | **HIGH** | Audio Upload (`audio.py` / `conversation_service.py`) | No upload byte cap; corrupted audio raised unhandled `RuntimeError` (HTTP 500) and ran FFmpeg synchronously on the event loop. | Added 10 MB `MAX_AUDIO_UPLOAD_BYTES` (`413`), format allowlist (`400`), `asyncio.to_thread` FFmpeg offload, and clean `422` error handling. Verified in `BE-04`. |
| `BUG-08` | **MEDIUM** | Device Registration (`devices.py` / `RegisterDeviceModal.jsx`) | Duplicate `POST /api/devices/register` silently overwrote existing devices with HTTP 200 instead of returning `409 Conflict` when rotation was not requested. | Added `rotate_token: bool = False`, returning `201 Created` for new devices, `409 Conflict` on duplicate without rotation, and `200 OK` on explicit rotation. Verified in `BE-04`. |
| `BUG-09` | **MEDIUM** | Frontend Chromium `/v` Regex (`RegisterDeviceModal.jsx`) | Chromium rejected `<input pattern="^[a-zA-Z0-9_-]+$">` with `Invalid character in character class` console error under Unicode Sets `/v` flag. | Escaped hyphen as `pattern="^[a-zA-Z0-9_\-]+$"` cleanly. Verified 0 console errors in `FE-B1`. |
| `BUG-10` | **MEDIUM** | TTS & Gemini Input Validation (`tts_service.py`, `gemini_service.py`) | Empty whitespace text was sent downstream to external APIs, and Gemini calls lacked an explicit `asyncio.wait_for` timeout guard. | Added non-empty validation (`ValueError`), `NoAudioReceived` handling, and 35s `asyncio.wait_for` timeout. Verified in `TTS-02` & `GEM-01`. |
| `BUG-11` | **LOW** | Frontend UX & Theme (`AnalyticsPage.jsx`, `AudioLogsPage.jsx`, `DeviceDetailPage.jsx`, `Layout.jsx`, `SettingsPage.jsx`) | Recharts tooltips lacked dark-mode styling; `AudioLogsPage` rendered `<audio>` for missing files (causing 404s); `DeviceDetailPage` didn't live-update from `RobotContext`; `Layout` popovers didn't close on click-outside; `SettingsPage` lacked save error display. | Added theme-aware Recharts styles, `has_file` backend flag, live `devices` sync, click-outside/Escape handler, and Settings error banner. Verified in `FE-B1` & `FE-B3`. |
| `BUG-12` | **LOW** | Simulator Proxy Bypass (`esp32_simulator.py`) | System `http_proxy` environment variables caused `httpx` / `websockets` to route `127.0.0.1` through the proxy, returning `400 Direct IP access is not allowed`. | Configured `trust_env=False` and `proxy=None` automatically for localhost/LAN targets. Verified in `SIM-01` & `SIM-02`. |

---

## 10. Security Findings

- **Verified Strong Controls:** HMAC-SHA256 device token hashing (`hmac.compare_digest`), signed dashboard tokens with expiry enforcement, `401` protection on all private REST and WebSocket endpoints, parameterized SQLAlchemy queries (SQLi test safe), 10 MB upload size cap (`413`), sliding-window rate limiter (`429`), no `GEMINI_API_KEY` or `api_token_hash` exposed in API responses or frontend bundles.
- **Advisory Note:** In production on Render, always generate unique strong values for `DEVICE_AUTH_SECRET`, `ADMIN_PASSWORD`, and `DASHBOARD_API_KEY` (already configured with `generateValue: true` / `sync: false` in `render.yaml`).

---

## 11. Performance Findings

- **Load Benchmark (`PERF-01`):** 1, 2, 5, and 10 concurrent WebSocket simulator devices connected and completed heartbeats in `87.5ms`, `87.4ms`, `109.2ms`, and `308.6ms` respectively with **0 errors**, while `/api/dashboard/overview` responded in `9.9ms–17.2ms`.
- **Voice Turn Optimization (`PERF-02`):** Switching `STT_PROVIDER=auto` from Gemini inline audio (`~41.8s`) to `SpeechRecognition` (`~0.73s`) with Gemini fallback reduced total server pipeline time from **`43.521s` to `3.297s`**.

---

## 12–19. Domain Verification Summaries

- **Frontend (Phases 2 & 11):** Tested via Vitest (`4/4`) and Playwright Chromium (`3/3`) across Dark Mode, Light Mode, `localStorage` persistence, all 7 sidebar routes, Back/Forward/Reload, interactive modals/menus, 7 viewports (`1920x1080` to `360x800`) with zero horizontal overflow, real-time `/ws/dashboard` updates, and `SIMULATOR` vs `ESP32` badge separation.
- **Backend & Database (Phases 3 & 4):** All 14 `pytest` tests passed; Alembic `0001_initial_schema` migration verified; PostgreSQL `postgres://` URL normalization and pool settings verified by unit test. Live PostgreSQL server execution is `BLOCKED` locally (not installed).
- **Gemini, STT & TTS (Phases 5, 6 & 7):** Live Gemini generation, conversation memory, deduplication, Hindi/Hinglish/English replies, Edge TTS EN/HI + FFmpeg PCM conversion, and acoustic silence gate all verified live (`PASS`).
- **WebSockets & Voice Pipeline (Phases 8 & 10):** Validated binary 16B protocol, sequence deduplication, gap tracking, superseding socket safety, multi-device concurrency, and complete `audio_start -> PCM -> STT -> Gemini -> TTS -> PCM -> playback_status -> resume_listening` loop (`PASS`).
- **ESP32 & Arduino Firmware (Phase 9):** Deep static review confirmed independent `I2S_NUM_0` (RX) and `I2S_NUM_1` (TX), non-strapping pins (`26/25/33`, `27/14/22/21`, `16/17`), `1kΩ+2kΩ` 5V->3.3V UART protection, FreeRTOS speaker ring buffer, and non-blocking `millis()` UNO servo control. Compiler execution (`arduino-cli`) and physical hardware tests remain `BLOCKED` on this host.

---

## 20. Deployment Readiness Checklist (Phase 14)

- [x] `render.yaml` Blueprint verified (Backend Docker Web Service + Frontend Static Site + Managed PostgreSQL)
- [x] `backend/Dockerfile` runs `alembic upgrade head` + `uvicorn --ws websockets` with system `ffmpeg`
- [x] `GET /api/health` configured as Render `healthCheckPath`
- [x] Ephemeral audio files auto-cleaned via TTL maintenance task
- [x] No hardcoded `localhost` URLs or real API keys in `render.yaml` or `.env.example`
- [ ] Set real `GEMINI_API_KEY`, `ADMIN_PASSWORD`, `FRONTEND_URL`, `VITE_API_BASE_URL` (`https://...`), and `VITE_WS_BASE_URL` (`wss://...`) in Render Dashboard during deployment

---

## 21. Remaining Issues & Gaps

1. **Physical Hardware & Compiler Verification (`BLOCKED`):** `esp32_brain.ino` and `arduino_motion.ino` have not yet been compiled with `arduino-cli` / Arduino IDE or tested on physical ESP32 + INMP441 + MAX98357A + UNO hardware.
2. **Managed PostgreSQL & Live Render Verification (`BLOCKED`):** Live PostgreSQL server queries and Render container deployment could not be executed from this Windows host (SQLite + Alembic verified locally).
3. **Firefox Cross-Browser Run (`NOT TESTED`):** Playwright tests ran on Chromium only.

---

## 22. Final Recommendation

**CONDITIONALLY PRODUCTION-READY (Software Server & Dashboard Ready; Hardware & Render Smoke Test Required).**  
The FastAPI backend, authentication/security controls, WebSocket binary protocol, bilingual STT/Gemini/TTS voice pipeline, and React SaaS dashboard passed all automated unit, integration, browser, load, and simulator tests after final fixes. Proceed to: (1) deploy to Render with Managed PostgreSQL and run a post-deploy smoke test, and (2) compile and flash `esp32_brain.ino` (ESP32 Core `v2.0.17`) and `arduino_motion.ino` in Arduino IDE to complete physical hardware validation.
