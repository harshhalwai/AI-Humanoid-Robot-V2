"""FastAPI application entrypoint for AI Humanoid Robot V2 Server."""

import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.routes import audio, auth, conversations, dashboard, devices, settings as settings_routes, ws
from app.config import get_settings
from app.core.logging import setup_logging
from app.database import Base, SessionLocal, engine
from app.models.device import Device
from app.services.audio_service import audio_service

from fastapi.responses import HTMLResponse

logger = logging.getLogger("ai_robot_v2.main")


async def _background_maintenance_loop() -> None:
    """Periodically clean expired ephemeral audio files and stale device heartbeats."""
    cfg = get_settings()
    while True:
        try:
            db = SessionLocal()
            try:
                removed = audio_service.cleanup_expired_audio(db)
                if removed:
                    logger.info("Cleaned up %d expired temporary audio files.", removed)

                cutoff = datetime.now(timezone.utc) - timedelta(seconds=cfg.WS_HEARTBEAT_TIMEOUT_SEC)
                stale_devices = (
                    db.query(Device)
                    .filter(
                        Device.connection_status == "ONLINE",
                        Device.last_heartbeat.isnot(None),
                        Device.last_heartbeat < cutoff,
                    )
                    .all()
                )
                for dev in stale_devices:
                    # Only mark stale if no active WebSocket is open
                    from app.core.websocket_manager import ws_manager

                    if not ws_manager.is_device_connected(dev.device_id):
                        dev.connection_status = "OFFLINE"
                        dev.operating_state = "IDLE"
                if stale_devices:
                    db.commit()
            finally:
                db.close()
        except Exception as exc:
            logger.warning("Maintenance loop error: %s", exc)
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    cfg = get_settings()
    # Ensure schema exists for local/test runs (Alembic handles production upgrades)
    Base.metadata.create_all(bind=engine)
    cfg.audio_dir_path.mkdir(parents=True, exist_ok=True)

    # Reset stale ONLINE flags left over from an abrupt previous process exit
    db = SessionLocal()
    try:
        db.query(Device).filter(Device.connection_status == "ONLINE").update(
            {"connection_status": "OFFLINE", "operating_state": "IDLE"}
        )
        db.commit()
    finally:
        db.close()

    task = asyncio.create_task(_background_maintenance_loop())
    logger.info("%s started (env=%s, model=%s)", cfg.APP_NAME, cfg.ENVIRONMENT, cfg.GEMINI_MODEL)
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        logger.info("%s shutting down.", cfg.APP_NAME)


def create_app() -> FastAPI:
    cfg = get_settings()
    application = FastAPI(
        title=cfg.APP_NAME,
        version=cfg.APP_VERSION,
        description="Cloud AI Server, Voice Processing Pipeline, and Real-Time Telemetry API for AI Humanoid Robot V2",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error. Check server logs for details."},
        )

    @application.get("/api/health", tags=["Health"])
    def health_check() -> dict[str, str | bool]:
        db_ok = False
        try:
            db = SessionLocal()
            try:
                db.execute(text("SELECT 1"))
                db_ok = True
            finally:
                db.close()
        except Exception as exc:
            logger.error("Health check DB error: %s", exc)

        return {
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "error",
            "gemini_configured": bool(cfg.GEMINI_API_KEY),
            "environment": cfg.ENVIRONMENT,
            "version": cfg.APP_VERSION,
        }

    application.include_router(auth.router)
    application.include_router(devices.router)
    application.include_router(conversations.router)
    application.include_router(audio.router)
    application.include_router(dashboard.router)
    application.include_router(settings_routes.router)
    application.include_router(ws.router)

    return application


app = create_app()

############################### my edit
from fastapi import FastAPI

@app.get("/", response_class=HTMLResponse)
async def root():
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>AI Humanoid Robot Backend</title>
        <style>
            body {
                background: #0f172a;
                color: white;
                font-family: Arial;
                text-align: center;
                padding: 70px 20px;
            }
            .card {
                background: #1e293b;
                padding: 35px;
                border-radius: 15px;
                max-width: 550px;
                margin: auto;
            }
            .status {
                color: #22c55e;
                font-weight: bold;
            }
            a {
                display: inline-block;
                margin: 15px;
                padding: 12px 20px;
                background: #4f46e5;
                color: white;
                text-decoration: none;
                border-radius: 8px;
            }
            
        </style>
    </head>
    <body>
        <div class="card">
            <h1>AI Humanoid Robot</h1>
            <h2>Backend Server</h2>
            <p class="status">● Server is Running</p>
            <p>FastAPI Backend is operational.</p>
            <a href="/docs">API Documentation</a>
            <a href="/api/health">Health Check</a>
        </div>
    </body>
    </html>
    """