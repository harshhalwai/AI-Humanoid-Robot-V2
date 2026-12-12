# AI Humanoid Robot V2

**Intelligent Voice Assistant, Cloud AI Server, and Real-Time Device Monitoring Dashboard**

AI Humanoid Robot V2 is a complete, production-oriented IoT + Cloud AI software and hardware ecosystem built around an **ESP32 DevKit V1** brain, **INMP441** I2S digital microphone, **MAX98357A** I2S audio amplifier, **Arduino UNO R3** servo controller, **FastAPI + WebSockets + PostgreSQL** backend, **Google Gemini** multimodal AI & speech pipeline, **Edge TTS + FFmpeg** voice synthesis, and a **React + Tailwind CSS** real-time SaaS monitoring dashboard.

---

## Key Capabilities

- **Hands-Free Continuous Voice Loop**: Half-duplex `LISTENING -> PROCESSING -> SPEAKING -> LISTENING` pipeline with on-device Voice Activity Detection (VAD) and no physical recording button.
- **Binary WebSocket Audio Protocol**: Low-latency 16 kHz, 16-bit mono `pcm_s16le` streaming over authenticated WebSockets (`WS`/`WSS`) without Base64 JSON bloat.
- **Bilingual Hindi & English Intelligence**: Automatic language detection for both Speech-to-Text and Text-to-Speech, powered by Google Gemini and Microsoft Edge neural voices.
- **Real-Time SaaS Dashboard**: Live dual-panel conversation console (`USER INPUT` vs `AI OUTPUT`), device telemetry, audio pipeline monitor, filterable logs, Recharts analytics, and dark/light theme support.
- **Hardware Motion Controller**: UART-bridged Arduino UNO R3 controlling eye pan/tilt, mouth, and head rotation servos via non-blocking `millis()` animation.
- **Render Cloud Ready**: Includes `Dockerfile`, `render.yaml` Blueprint, Alembic database migrations, and ephemeral-storage-safe audio lifecycle management.

---

## Documentation

This project maintains two dedicated, comprehensive guides:

1. **[README_SERVER.md](./README_SERVER.md)** — Complete software server architecture, FastAPI backend, WebSocket binary protocol, STT/Gemini/TTS voice pipeline, PostgreSQL schema, React dashboard, simulator, testing, and Render deployment guide.
2. **[README_HARDWARE.md](./README_HARDWARE.md)** — Complete hardware component list, ESP32 DevKit V1 / INMP441 / MAX98357A / Arduino UNO R3 pinouts, 3.3V-to-5V UART logic-level shifting, power supply & common ground design, ASCII & Mermaid wiring diagrams, firmware setup, and hardware troubleshooting.

---

## Project Structure

```text
AI-HUMANOID-ROBOT-V2/
├── backend/                 # FastAPI server, SQLAlchemy models, Alembic migrations, AI/Audio services
├── frontend/                # React + Vite + Tailwind CSS + Recharts real-time control dashboard
├── firmware/
│   ├── esp32_brain/         # ESP32 DevKit V1 I2S + VAD + WebSocket firmware
│   └── arduino_motion/      # Arduino UNO R3 non-blocking 4-servo motion firmware
├── simulator/               # Python ESP32 WebSocket simulator (clearly labeled in dashboard)
├── tests/                   # Automated pytest suite covering API, Gemini, STT, TTS, and WebSockets
├── render.yaml              # Render Blueprint (PostgreSQL + Backend Web Service + Frontend Static Site)
├── README_SERVER.md         # Software & Cloud Architecture Guide
└── README_HARDWARE.md       # Hardware Wiring & Firmware Guide
```
