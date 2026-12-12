# AI Humanoid Robot V2 — Software Server & Cloud Architecture Guide

> **Scope of This Document:** This guide explains the complete software ecosystem—backend FastAPI server, PostgreSQL database, WebSocket binary audio protocol, Speech-to-Text (STT), Google Gemini AI integration, Text-to-Speech (TTS), React SaaS monitoring dashboard, ESP32 simulator, automated testing, and Render cloud deployment.  
> For physical hardware wiring, pinouts, voltage shifting, and microcontroller flashing, see **[README_HARDWARE.md](./README_HARDWARE.md)**.

---

## 1. Project Introduction

AI Humanoid Robot V2 is a cloud-connected conversational AI platform built to power a physical humanoid robot. Instead of running heavy speech recognition, large language models, or neural speech synthesis on a resource-constrained microcontroller, the robot streams captured voice audio over Wi-Fi to a dedicated **FastAPI Cloud Server**, which orchestrates:

1. **Speech Recognition (STT)** in English and Hindi.
2. **Contextual Reasoning** via the **Google Gemini API** with persistent conversation memory.
3. **Neural Speech Synthesis (TTS)** via **Edge TTS** + **FFmpeg** audio transcoding.
4. **Real-Time Telemetry & Control** pushed live to a **React + Tailwind CSS SaaS Dashboard** over WebSockets.

---

## 2. Project Objective

- Provide an automatic, hands-free voice conversation loop (`LISTENING -> PROCESSING -> SPEAKING -> LISTENING`) with no manual recording button required.
- Stream raw 16-bit PCM audio cleanly over authenticated binary WebSockets rather than bloating payloads with Base64 JSON.
- Support both **English (`en`)** and **Hindi (`hi`)** speech input and spoken output seamlessly.
- Store every device, conversation session, utterance, audio metadata record, and structured system log in **PostgreSQL**.
- Present genuine, non-mocked real-time device status, transcripts, AI outputs, and playback telemetry in a modern web control center.
- Deploy cleanly on **Render** (Web Service + Static Site + Managed PostgreSQL).

---

## 3. Complete System Architecture

The software ecosystem consists of four decoupled layers:

1. **Edge Clients (ESP32 Firmware or Python Simulator)**: Authenticates via a device token, streams 16 kHz mono PCM speech chunks, receives synthesized PCM audio chunks, and reports playback status.
2. **FastAPI Cloud Backend**: Manages WebSocket connections (`ConnectionManager`), executes the STT -> Gemini -> TTS pipeline, persists state to PostgreSQL via SQLAlchemy, and broadcasts events to dashboard observers.
3. **PostgreSQL Database (with Alembic Migrations)**: Stores devices, hashed API tokens, conversation sessions, messages, temporary audio metadata, runtime settings, and structured logs.
4. **React SaaS Dashboard**: Connects via REST (`Axios`) and WebSockets (`/ws/dashboard`) to monitor devices, inspect live dual-panel conversations, review analytics, and configure robot settings.

---

## 4. Server Architecture Diagram

```mermaid
flowchart LR
    subgraph Edge["Edge Clients"]
        ESP["ESP32 DevKit V1"]
        SIM["Python ESP32 Simulator"]
    end

    subgraph Cloud["FastAPI Cloud Backend (Uvicorn + WebSockets)"]
        WS["WebSocket Gateway<br/>/ws/device/{id} & /ws/dashboard"]
        API["REST API Routes<br/>/api/devices, /conversations, /audio, /settings"]
        PIPE["Conversation Pipeline<br/>conversation_service.py"]
        STT["STT Service<br/>Gemini / Google Cloud / Fallback"]
        GEM["Gemini Service<br/>google-genai + Memory"]
        TTS["TTS Service<br/>Edge TTS + FFmpeg"]
        AUD["Ephemeral Audio Store<br/>tmp_audio + TTL Cleanup"]
    end

    DB[("PostgreSQL<br/>SQLAlchemy + Alembic")]
    UI["React + Vite + Tailwind<br/>Real-Time Dashboard"]

    ESP <-->|"WSS Binary PCM + JSON"| WS
    SIM <-->|"WS/WSS Binary PCM + JSON"| WS
    WS --> PIPE
    PIPE --> STT --> GEM --> TTS
    TTS --> AUD
    PIPE --> WS
    PIPE --> DB
    API --> DB
    UI <-->|"HTTPS REST + WSS Events"| API
    UI <-->|"WSS /ws/dashboard"| WS
```

---

## 5. Complete Voice Communication Workflow

```mermaid
sequenceDiagram
    participant D as ESP32 / Simulator
    participant S as FastAPI Server
    participant G as Gemini API (STT + LLM)
    participant T as Edge TTS + FFmpeg
    participant UI as React Dashboard

    D->>S: Connect /ws/device/{id} + X-Device-Token
    S->>D: {"type": "auth_ok"}
    S->>UI: DEVICE_CONNECTED

    Note over D: VAD detects speech start
    D->>S: {"type": "audio_start", stream_id, sample_rate: 16000}
    D->>S: Binary Frames (16B Header + pcm_s16le)
    S-->>D: {"type": "audio_ack", seq}
    D->>S: {"type": "audio_end", stream_id}

    S->>UI: VOICE_RECEIVED & TRANSCRIPTION_STARTED
    S->>G: Audio WAV -> Structured STT (en/hi)
    G-->>S: {language, text}
    S->>UI: TRANSCRIPTION_COMPLETED

    S->>UI: AI_PROCESSING
    S->>G: Conversation History + Prompt -> Reply
    G-->>S: Natural Spoken Text
    S->>UI: AI_RESPONSE_GENERATED

    S->>T: Text + Language -> Edge TTS MP3 -> FFmpeg 16kHz PCM
    T-->>S: pcm_s16le + wav_bytes
    S->>UI: AUDIO_GENERATED

    S->>D: {"type": "tts_start", response_id, motion_command: "SPEAK_START"}
    D-->>S: {"type": "playback_status", status: "received"}
    S->>D: Binary Frames (Direction=2 Downlink PCM)
    D-->>S: {"type": "playback_status", status: "playing"}
    S->>D: {"type": "tts_end", response_id, motion_command: "SPEAK_STOP"}
    S->>UI: AUDIO_SENT

    D-->>S: {"type": "playback_status", status: "completed"}
    S->>D: {"type": "resume_listening", motion_command: "IDLE"}
    S->>UI: PLAYBACK_COMPLETED
```

---

## 6. ESP32-to-Server Communication

1. When powered on, the ESP32 connects to Wi-Fi and opens a WebSocket (`WS` on LAN or `WSS` on Render) to `/ws/device/{device_id}`.
2. Authentication is validated against the HMAC-SHA256 hashed `api_token_hash` stored in PostgreSQL (`devices` table).
3. On successful authentication, the server marks the device `ONLINE`, sets `operating_state = LISTENING`, sends `auth_ok` with audio parameters, and broadcasts `DEVICE_CONNECTED` to the dashboard.
4. Periodic `heartbeat` JSON messages update `wifi_signal` (RSSI), `battery_level`, `firmware_version`, and `last_heartbeat`.
5. If the WebSocket disconnects unexpectedly, the server catches `WebSocketDisconnect`, marks the device `OFFLINE`, and broadcasts `DEVICE_DISCONNECTED`. The ESP32 automatically reconnects every 3 seconds.

---

## 7. WebSocket Architecture

The backend (`app/core/websocket_manager.py`) runs a thread/async-safe `ConnectionManager` managing two distinct WebSocket pools:

- **Device Pool (`device_connections: dict[str, WebSocket]`)**: One active authenticated socket per `device_id`. New connections for an existing `device_id` cleanly supersede stale sockets.
- **Dashboard Pool (`dashboard_connections: set[WebSocket]`)**: Zero or more authenticated operator browser tabs receiving real-time JSON events (`DEVICE_CONNECTED`, `VOICE_RECEIVED`, `TRANSCRIPTION_COMPLETED`, `AI_RESPONSE_GENERATED`, `AUDIO_GENERATED`, `AUDIO_SENT`, `PLAYBACK_COMPLETED`, `DEVICE_DISCONNECTED`).

---

## 8. Audio Processing Pipeline

All real-time audio between edge devices and the server uses **16,000 Hz, 16-bit signed little-endian, 1-channel (mono) raw PCM (`pcm_s16le`)**:

1. **Uplink Reconstruction**: Incoming binary frames are parsed via `parse_binary_audio_frame()`, correlated by `CRC32(stream_id)`, validated against `WS_MAX_AUDIO_DURATION_SEC`, and accumulated in memory.
2. **WAV Wrapping (`audio_converter.py`)**: On `audio_end`, raw PCM bytes are wrapped into a standard RIFF WAV header in memory (`pcm_to_wav_bytes`).
3. **Ephemeral Retention (`audio_service.py`)**: If `AUDIO_RETENTION_ENABLED=true`, temporary `.wav` clips are saved in `AUDIO_TEMP_DIR` with an `expires_at` timestamp. A background maintenance loop runs every 60 seconds to delete expired files from disk and update DB records to `EXPIRED`, keeping Render's ephemeral filesystem bounded.

---

## 9. Speech-to-Text Explanation

`backend/app/services/stt_service.py` defines an extensible `BaseSTTProvider` interface with three replaceable implementations:

1. **`SpeechRecognitionSTTProvider` (`STT_PROVIDER=auto` or `speech_recognition`)**: Low-latency (~0.7s) primary speech recognition when `GOOGLE_STT_API_KEY` is not set, with automatic fallback to `GeminiSTTProvider` when empty or unavailable.
2. **`GeminiSTTProvider` (`STT_PROVIDER=gemini`)**: Sends the 16 kHz WAV audio directly to `gemini-3.5-flash-lite` using `response_schema=_GeminiTranscriptSchema` (`{"language": "en"|"hi", "text": "..."}`) for high-accuracy bilingual English and Devanagari Hindi transcription without requiring a separate Google Cloud service account.
3. **`GoogleCloudSTTProvider` (`STT_PROVIDER=google_cloud`)**: Used automatically first in `auto` mode when `GOOGLE_STT_API_KEY` is supplied, providing sub-second bilingual `en-IN`/`hi-IN` recognition via Google Cloud Speech-to-Text v1 REST API.

> An acoustic RMS/peak silence gate also inspects incoming WAV frames before external API calls so dead-mic or pure-silence buffers return immediately (`< 5ms`) without wasting API quota.

---

## 10. Gemini API Integration

`backend/app/services/gemini_service.py` isolates all LLM logic:

- **API Key Security**: Reads `GEMINI_API_KEY` strictly from environment variables via Pydantic `Settings`. Never hardcoded or exposed in API responses.
- **Bilingual Instructions**: Automatically detects Hindi (Devanagari script or STT language tag) and instructs Gemini to answer naturally in the user's language without markdown symbols or emojis that break TTS.
- **Request Deduplication**: Maintains an LRU `OrderedDict` keyed by `request_id`/`stream_id` so network retries never invoke Gemini twice for the same utterance.
- **Retries & Rate-Limit Handling**: Retries transient `429` and `5xx` `APIError` responses up to 3 attempts with linear/exponential backoff.

---

## 11. Conversation Memory

When `generate_reply()` runs, it queries the `messages` table for the last `CONVERSATION_HISTORY_LIMIT` (default `12`) turns belonging to the current `conversation_id`, maps `USER` -> `"user"` and `AI` -> `"model"` `types.Content` objects, and appends the new user message. This gives the humanoid robot true multi-turn contextual memory across the session.

---

## 12. Text-to-Speech Processing

`backend/app/services/tts_service.py` synthesizes spoken replies using **Edge TTS**:

- **Automatic Voice Selection**:
  - English (`en`): `TTS_VOICE_EN` (default `en-US-AriaNeural`)
  - Hindi (`hi`): `TTS_VOICE_HI` (default `hi-IN-SwaraNeural`)
- **Configurable Speaking Rate**: Controlled via `TTS_SPEAKING_RATE` (e.g., `+0%`, `+15%`, `-10%`).
- **FFmpeg Transcoding**: Edge TTS outputs MP3, which `convert_audio_to_pcm16_wav()` converts via FFmpeg into raw `16000 Hz`, 16-bit mono `pcm_s16le` (for zero-decoder playback on ESP32) and `.wav` (for dashboard `<audio>` playback). Temporary MP3 files are deleted immediately in a `finally` block.

---

## 13. Audio Response Transmission

Once TTS completes:
1. A unique `response_id` (`resp_<hex>`) is generated and linked to both the `AI` `Message` row and `AudioRecord` row.
2. Server sets device `operating_state = SPEAKING` and sends `tts_start` JSON metadata (`response_id`, `total_chunks`, `total_bytes`, `duration_ms`, `motion_command: "SPEAK_START"`).
3. Server splits the PCM buffer into `WS_AUDIO_CHUNK_SIZE` (2048-byte) slices, wraps each with a 16-byte downlink binary header (`direction = 2`), and streams them sequentially.
4. Server sends `tts_end` (`motion_command: "SPEAK_STOP"`) and updates `audio_status = SENT`.
5. As the ESP32 receives and plays the audio, it sends `playback_status` (`received` -> `playing` -> `completed` or `failed`), updating PostgreSQL and emitting `PLAYBACK_COMPLETED` to the dashboard.

---

## 14. Backend Folder Structure

```text
backend/
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       └── 0001_initial_schema.py
├── app/
│   ├── api/routes/
│   │   ├── audio.py
│   │   ├── auth.py
│   │   ├── conversations.py
│   │   ├── dashboard.py
│   │   ├── devices.py
│   │   ├── settings.py
│   │   └── ws.py
│   ├── core/
│   │   ├── logging.py
│   │   ├── security.py
│   │   └── websocket_manager.py
│   ├── models/
│   │   ├── audio.py
│   │   ├── conversation.py
│   │   ├── device.py
│   │   ├── message.py
│   │   └── system_log.py
│   ├── schemas/
│   │   ├── conversation.py
│   │   ├── device.py
│   │   └── websocket.py
│   ├── services/
│   │   ├── audio_service.py
│   │   ├── conversation_service.py
│   │   ├── gemini_service.py
│   │   ├── settings_service.py
│   │   ├── stt_service.py
│   │   └── tts_service.py
│   ├── utils/
│   │   ├── audio_converter.py
│   │   └── validators.py
│   ├── config.py
│   ├── database.py
│   ├── dependencies.py
│   └── main.py
├── alembic.ini
├── Dockerfile
├── requirements.txt
└── .env.example
```

---

## 15. Frontend Folder Structure

```text
frontend/
├── src/
│   ├── components/
│   │   ├── AudioMonitorCard.jsx
│   │   ├── DeviceCard.jsx
│   │   ├── HeroBanner.jsx
│   │   ├── KpiCards.jsx
│   │   ├── Layout.jsx
│   │   ├── LiveActivityFeed.jsx
│   │   └── RegisterDeviceModal.jsx
│   ├── context/
│   │   ├── AuthContext.jsx
│   │   ├── RobotContext.jsx
│   │   └── ThemeContext.jsx
│   ├── pages/
│   │   ├── AnalyticsPage.jsx
│   │   ├── AudioLogsPage.jsx
│   │   ├── ConversationsPage.jsx
│   │   ├── DashboardPage.jsx
│   │   ├── DeviceDetailPage.jsx
│   │   ├── DevicesPage.jsx
│   │   ├── LiveConsolePage.jsx
│   │   ├── LoginPage.jsx
│   │   └── SettingsPage.jsx
│   ├── services/
│   │   ├── api.js
│   │   └── wsClient.js
│   ├── App.jsx
│   ├── index.css
│   └── main.jsx
├── index.html
├── package.json
├── postcss.config.js
├── tailwind.config.js
├── vite.config.js
└── .env.example
```

---

## 16. Database Schema

Managed via SQLAlchemy 2.0 + Alembic (`0001_initial_schema.py`):

| Table | Key Columns | Purpose |
| :--- | :--- | :--- |
| `devices` | `id`, `device_id` (unique), `device_name`, `api_token_hash`, `device_type` (`esp32` \| `simulator`), `firmware_version`, `ip_address`, `connection_status`, `operating_state`, `last_heartbeat`, `connected_at`, `wifi_signal`, `battery_level` | Device registry, hashed tokens, live status & telemetry |
| `conversations` | `id`, `device_id`, `session_id` (unique), `started_at`, `ended_at`, `language`, `status` | Conversation session grouping |
| `messages` | `id`, `conversation_id` (FK), `device_id`, `sender` (`USER` \| `AI`), `message_text`, `language`, `timestamp`, `processing_status`, `processing_duration`, `audio_status`, `response_id` | Ordered conversation transcripts and playback tracking |
| `audio_records` | `id`, `audio_id` (unique), `device_id`, `conversation_id`, `response_id`, `audio_type`, `audio_format`, `sample_rate`, `channels`, `duration`, `byte_size`, `storage_reference`, `processing_status`, `expires_at` | Audio metadata and ephemeral file expiry tracking |
| `system_logs` | `id`, `device_id`, `log_level`, `event_type`, `message`, `metadata_json`, `timestamp` | Filterable structured event console |
| `system_settings` | `id`, `key` (unique), `value`, `updated_at` | Runtime-editable personality, voices, retention, and mode |

---

## 17. All API Endpoints

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Server, DB connectivity, and Gemini readiness check (used by Render) |
| `POST` | `/api/auth/login` | Public | Authenticates operator (`ADMIN_USERNAME`/`ADMIN_PASSWORD`) and returns signed token |
| `GET` | `/api/auth/me` | Dashboard | Verifies current dashboard bearer token |
| `GET` | `/api/devices` | Dashboard | Lists all registered devices (never returns tokens/hashes) |
| `GET` | `/api/devices/{device_id}` | Dashboard | Returns detailed device telemetry |
| `POST` | `/api/devices/register` | Dashboard / Bootstrap | Registers device or simulator and returns raw `api_token` once |
| `POST` | `/api/devices/{device_id}/heartbeat` | Device Token | Updates `ONLINE` status, RSSI, battery, IP, operating state |
| `POST` | `/api/devices/{device_id}/disconnect` | Device / Dashboard | Marks device `OFFLINE` and closes active WebSocket |
| `GET` | `/api/conversations` | Dashboard | Lists recent conversation sessions |
| `GET` | `/api/conversations/{conversation_id}` | Dashboard | Returns conversation metadata and ordered messages |
| `GET` | `/api/conversations/{conversation_id}/messages` | Dashboard | Lists messages for a conversation |
| `GET` | `/api/audio` | Dashboard | Lists recent audio records |
| `POST` | `/api/audio/upload` | Device / Dashboard | HTTP audio upload fallback running full STT -> Gemini -> TTS pipeline |
| `GET` | `/api/audio/{audio_id}` | Dashboard | Metadata for a single audio record |
| `GET` | `/api/audio/{audio_id}/download` | Dashboard | Streams retained temporary `.wav` clip |
| `GET` | `/api/dashboard/overview` | Dashboard | Live KPIs (connected devices, conversations, questions, uptime) |
| `GET` | `/api/dashboard/activity` | Dashboard | Filterable, paginated system logs + recent messages |
| `GET` | `/api/dashboard/analytics` | Dashboard | 24h timeline, latency, language, and audio status aggregations |
| `GET` | `/api/settings` | Dashboard | Reads non-secret runtime robot configuration |
| `PUT` | `/api/settings` | Dashboard | Updates personality prompt, STT/TTS config, retention, and mode |
| `POST` | `/api/settings/test-gemini` | Dashboard | Live connectivity test to Gemini API |
| `WS` | `/ws/device/{device_id}` | Device Token | Bidirectional binary audio + JSON control WebSocket |
| `WS` | `/ws/dashboard` | Dashboard | Real-time dashboard event stream & servo test commands |

---

## 18. WebSocket Event Protocol

### Binary Frame Header (16 bytes, Little-Endian `<2sBBIII`)

| Byte Offset | Size | Type | Meaning |
| :--- | :--- | :--- | :--- |
| `0..1` | 2 | `char[2]` | Magic bytes `"AR"` (`0x41 0x52`) |
| `2` | 1 | `uint8` | Protocol version (`1`) |
| `3` | 1 | `uint8` | Direction (`1` = Uplink Mic -> Server, `2` = Downlink Server -> Speaker) |
| `4..7` | 4 | `uint32` | `CRC32(stream_id)` or `CRC32(response_id)` |
| `8..11` | 4 | `uint32` | Zero-based chunk sequence number |
| `12..15` | 4 | `uint32` | Raw PCM payload byte length immediately following header |

### Control & Dashboard Events

- **Device -> Server**: `auth`, `heartbeat`, `audio_start`, `audio_end`, `text_input` (simulator), `playback_status` (`received` | `playing` | `completed` | `failed`)
- **Server -> Device**: `auth_ok`, `audio_start_ack`, `audio_ack`, `tts_start`, `tts_end`, `resume_listening`, `motion_command`, `pipeline_error`
- **Server -> Dashboard**: `DEVICE_CONNECTED`, `DEVICE_HEARTBEAT`, `DEVICE_DISCONNECTED`, `DEVICE_REGISTERED`, `VOICE_RECEIVED`, `TRANSCRIPTION_STARTED`, `TRANSCRIPTION_COMPLETED`, `AI_PROCESSING`, `AI_RESPONSE_GENERATED`, `AUDIO_GENERATED`, `AUDIO_SENT`, `PLAYBACK_STATUS`, `PLAYBACK_COMPLETED`, `PLAYBACK_FAILED`, `SETTINGS_UPDATED`

---

## 19. Dashboard Explanation

- **Theme**: Supports Dark Mode (`#090D16` background, `#0F1624` cards, `#10B981` emerald accents) and Light Mode (`#F8FAFC` background, `#FFFFFF` cards, `#059669` emerald), persisted in `localStorage`.
- **Sidebar & Navbar**: Collapsible 240px navigation bar (`AI ROBOT CONTROL`) with live device connection badge, server/WebSocket status pill, real-time notification popover, theme switcher, and operator profile menu.
- **Live Conversation Console (`/console`)**: Side-by-side `USER INPUT` and `AI OUTPUT` panels showing language badges, processing times, and audio playback lifecycle (`GENERATED -> SENT -> PLAYED`), paired with a searchable, filterable Live Activity Console (`INFO`, `WARNING`, `ERROR`, `DEVICE`, `AUDIO`, `AI`, `CONNECTION`).
- **Analytics (`/analytics`)**: Recharts bar, area, and pie charts driven by live database aggregations.

---

## 20. Device Monitoring System

Every device card displays its hardware vs simulator distinction (`ESP32` blue badge vs `SIMULATOR` amber badge), `ONLINE`/`OFFLINE` status, `operating_state` (`LISTENING`, `PROCESSING`, `SPEAKING`, `IDLE`), IP address, firmware version, Wi-Fi RSSI, battery level, and live connection duration. Clicking **Details** opens `/devices/{device_id}` with servo test buttons (`HEAD_NOD`, `EYE_LEFT`, etc.) and device-scoped logs.

---

## 21. Authentication and Security

- **Hashed Device Tokens**: Raw tokens (`ahr_dev_...`) are shown only once on registration and stored as keyed `HMAC-SHA256` digests using `DEVICE_AUTH_SECRET`, verified via constant-time `hmac.compare_digest`.
- **Dashboard Operator Auth**: Signed HMAC bearer tokens with configurable expiry (`AUTH_TOKEN_EXPIRE_HOURS`), plus optional `DASHBOARD_API_KEY` header for automation.
- **Zero Secret Leakage**: `GEMINI_API_KEY`, `DEVICE_AUTH_SECRET`, and `api_token_hash` are never returned by any REST or WebSocket endpoint or embedded in frontend JavaScript.
- **Rate Limiting & CORS**: Sliding-window per-IP rate limiter (`RATE_LIMIT_REQUESTS_PER_MINUTE`) and strict `FRONTEND_URL` CORS allowlist in production.

---

## 22. Environment Variables

See [`backend/.env.example`](./backend/.env.example) and [`frontend/.env.example`](./frontend/.env.example):

- `GEMINI_API_KEY` — Your Google Gemini API key (required).
- `GEMINI_MODEL` — Gemini model ID (default `gemini-3.5-flash-lite`).
- `DATABASE_URL` — PostgreSQL URL (`postgresql+psycopg://...`; Render `postgres://` is auto-normalized).
- `DEVICE_AUTH_SECRET` — Strong random secret for device token HMAC and dashboard session signing.
- `ADMIN_USERNAME` / `ADMIN_PASSWORD` — Operator dashboard login credentials.
- `DASHBOARD_API_KEY` — Optional API key for headless admin scripts.
- `FRONTEND_URL` — Allowed frontend origin(s) for CORS.
- `ENVIRONMENT` — `development` | `production` | `testing`.
- `VITE_API_BASE_URL` / `VITE_WS_BASE_URL` — Frontend build-time backend URLs (`https://...` and `wss://...` on Render).

---

## 23. Local Installation

### Prerequisites
- Python 3.11+ (tested on 3.11 and 3.13)
- Node.js 18+ and npm
- PostgreSQL (or SQLite for rapid local testing)
- FFmpeg (optional on Windows/macOS because `imageio-ffmpeg` bundles a static binary automatically; required on Linux/Docker)

---

## 24. Backend Execution

```bash
cd AI-HUMANOID-ROBOT-V2/backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set GEMINI_API_KEY, DEVICE_AUTH_SECRET, ADMIN_PASSWORD
alembic upgrade head
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000 --ws websockets
```

Verify health at `http://127.0.0.1:8000/api/health`.

---

## 25. Frontend Execution

```bash
cd AI-HUMANOID-ROBOT-V2/frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api` and `/ws` directly to `127.0.0.1:8000`.

---

## 26. Gemini API Configuration

1. Obtain an API key from Google AI Studio.
2. Set `GEMINI_API_KEY=<your-key>` in `backend/.env` (local) or Render Dashboard Environment Variables (production).
3. Use `GEMINI_MODEL=gemini-3.5-flash-lite` (or `gemini-3.5-flash`).
4. Verify inside the Dashboard under **Settings -> Test Gemini Connection**.

---

## 27. PostgreSQL Configuration

- Local PostgreSQL example:
  `DATABASE_URL=postgresql+psycopg://robot_admin:secret@localhost:5432/ai_humanoid_robot_v2`
- Apply schema migrations:
  `alembic upgrade head`
- Connection pooling (`pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`, `pool_recycle=1800`) is automatically enabled for PostgreSQL URLs.

---

## 28. Render Backend Deployment

You can deploy the entire stack using the root [`render.yaml`](./render.yaml) Blueprint, or configure the Backend Web Service manually:

- **Runtime**: Docker (`backend/Dockerfile`)
- **Root Directory**: `backend`
- **Health Check Path**: `/api/health`
- **Container Startup Command** (built into `Dockerfile`):
  `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --ws websockets`
- **Required Env Vars**: `GEMINI_API_KEY`, `DATABASE_URL` (linked from Render PostgreSQL), `DEVICE_AUTH_SECRET`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `FRONTEND_URL` (`https://<your-frontend>.onrender.com`), `ENVIRONMENT=production`.

---

## 29. Render Frontend Deployment

- **Service Type**: Render Static Site
- **Root Directory**: `frontend`
- **Build Command**: `npm ci && npm run build`
- **Publish Directory**: `dist`
- **Rewrite Rule**: `/* -> /index.html` (for React Router client-side routes)
- **Env Vars**:
  - `VITE_API_BASE_URL=https://<your-backend>.onrender.com`
  - `VITE_WS_BASE_URL=wss://<your-backend>.onrender.com`

---

## 30. Troubleshooting

- **WebSocket 401/4001 on Device Connect**: Verify `DEVICE_ID` matches the registered ID and `X-Device-Token` matches the token issued when registering (tokens are HMAC-hashed with `DEVICE_AUTH_SECRET`, so changing `DEVICE_AUTH_SECRET` invalidates prior tokens).
- **CORS Error in Browser**: Ensure `FRONTEND_URL` in the backend matches the exact frontend origin (`https://...onrender.com`, no trailing slash).
- **Gemini 404 Model Not Found**: Ensure `GEMINI_MODEL` is set to a supported model for your key (e.g. `gemini-3.5-flash-lite` or `gemini-3.5-flash`).
- **Audio Download Returns 404 After Some Time**: Expected when `AUDIO_RETENTION_SECONDS` expires or Render restarts the container (ephemeral disk).

---

## 31. Testing Procedures

### Automated Pytest Suite

```bash
cd AI-HUMANOID-ROBOT-V2/backend
.\.venv\Scripts\pytest.exe ..\tests -v
```

Covers health, auth, device registration/token hashing, binary protocol framing, English & Hindi Edge TTS + FFmpeg, live Gemini STT, HTTP audio upload, and full device + dashboard WebSocket pipeline.

### Python ESP32 Simulator

```bash
# Spoken audio end-to-end test + disconnect/reconnect test
.\.venv\Scripts\python.exe ..\simulator\esp32_simulator.py --server http://127.0.0.1:8000 --mode audio --test-reconnect

# Documented Hindi test transcript
.\.venv\Scripts\python.exe ..\simulator\esp32_simulator.py --mode text --phrase "नमस्ते, आप कैसे हैं?"
```

---

## 32. Known Limitations

- **Ephemeral Render Disk**: Retained `.wav` files in `tmp_audio` are cleared automatically on TTL expiry and lost on Render container restarts/redeploys. Long-term audio archival requires connecting external object storage (e.g., S3/R2/GCS).
- **Half-Duplex Mode**: Microphone listening pauses while the robot speaks to avoid acoustic echo feedback.
- **Render Free Tier Cold Starts**: Free Render Web Services spin down after 15 minutes of inactivity, causing the ESP32 to wait briefly while the backend wakes up before reconnecting.

---

## 33. Future Improvements

- Optional S3/Cloudflare R2 storage adapter in `audio_service.py` for permanent audio retention.
- Acoustic Echo Cancellation (AEC) for full-duplex barge-in interruption while speaking.
- Multi-user RBAC and OAuth2 login for enterprise fleet management.
- Over-the-Air (OTA) firmware updates triggered from the Device Details page.
