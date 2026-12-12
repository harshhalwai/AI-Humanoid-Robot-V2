"""Dashboard metrics, live activity logs, and analytics routes."""

import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import require_dashboard_auth
from app.models.audio import AudioRecord
from app.models.conversation import Conversation
from app.models.device import Device
from app.models.message import Message
from app.models.system_log import SystemLog
from app.schemas.conversation import DashboardOverviewResponse, MessageResponse, SystemLogResponse
from app.services.settings_service import get_runtime_settings

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])

SERVER_START_TIME = time.monotonic()


@router.get("/overview", response_model=DashboardOverviewResponse)
def get_dashboard_overview(
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> DashboardOverviewResponse:
    """Return live KPIs and server status computed strictly from PostgreSQL/SQLite."""
    settings = get_settings()
    runtime = get_runtime_settings(db)

    connected_devices = (
        db.query(func.count(Device.id)).filter(Device.connection_status == "ONLINE").scalar() or 0
    )
    total_devices = db.query(func.count(Device.id)).scalar() or 0
    simulator_online = (
        db.query(func.count(Device.id))
        .filter(Device.connection_status == "ONLINE", Device.device_type == "simulator")
        .scalar()
        or 0
    )
    total_conversations = db.query(func.count(Conversation.id)).scalar() or 0
    questions_processed = (
        db.query(func.count(Message.id)).filter(Message.sender == "USER").scalar() or 0
    )
    ai_responses = (
        db.query(func.count(Message.id)).filter(Message.sender == "AI").scalar() or 0
    )
    avg_dur = (
        db.query(func.avg(Message.processing_duration))
        .filter(Message.sender == "AI", Message.processing_duration.isnot(None))
        .scalar()
    )
    last_msg = db.query(Message).order_by(Message.timestamp.desc()).first()
    last_hb = (
        db.query(Device.last_heartbeat)
        .filter(Device.last_heartbeat.isnot(None))
        .order_by(Device.last_heartbeat.desc())
        .first()
    )
    last_comm = last_msg.timestamp if last_msg else (last_hb[0] if last_hb else None)

    return DashboardOverviewResponse(
        server_status="ONLINE",
        environment=settings.ENVIRONMENT,
        uptime_seconds=round(time.monotonic() - SERVER_START_TIME, 1),
        connected_devices=connected_devices,
        total_devices=total_devices,
        simulator_devices_online=simulator_online,
        total_conversations=total_conversations,
        questions_processed=questions_processed,
        ai_responses_generated=ai_responses,
        avg_processing_duration_sec=round(float(avg_dur or 0.0), 3),
        current_operating_mode=runtime.operating_mode,
        last_communication=last_comm,
        gemini_configured=bool(settings.GEMINI_API_KEY),
    )


@router.get("/activity")
def get_dashboard_activity(
    log_level: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    device_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> dict[str, Any]:
    """Return filterable, paginated system logs plus recent messages for the Live Console."""
    query = db.query(SystemLog)
    if log_level and log_level != "ALL":
        query = query.filter(SystemLog.log_level == log_level.upper())
    if event_type and event_type != "ALL":
        query = query.filter(SystemLog.event_type == event_type.upper())
    if device_id:
        query = query.filter(SystemLog.device_id == device_id)
    if search:
        query = query.filter(SystemLog.message.ilike(f"%{search}%"))

    total_logs = query.count()
    logs = query.order_by(SystemLog.timestamp.desc(), SystemLog.id.desc()).offset(offset).limit(limit).all()

    recent_messages = (
        db.query(Message)
        .order_by(Message.timestamp.desc(), Message.id.desc())
        .limit(40)
        .all()
    )
    recent_messages.reverse()

    return {
        "total_logs": total_logs,
        "logs": [SystemLogResponse.model_validate(item).model_dump(mode="json") for item in logs],
        "recent_messages": [
            MessageResponse.model_validate(m).model_dump(mode="json") for m in recent_messages
        ],
    }


@router.get("/analytics")
def get_dashboard_analytics(
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> dict[str, Any]:
    """Return real aggregated analytics for Recharts visualizations."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=24)

    messages = (
        db.query(Message)
        .filter(Message.timestamp >= since)
        .order_by(Message.timestamp.asc())
        .all()
    )
    hourly_buckets: dict[str, dict[str, Any]] = {}
    for offset_h in range(23, -1, -1):
        dt = now - timedelta(hours=offset_h)
        label = dt.strftime("%H:00")
        hourly_buckets[label] = {
            "hour": label,
            "questions": 0,
            "responses": 0,
            "avg_latency": 0.0,
            "_lat_sum": 0.0,
            "_lat_count": 0,
        }

    for msg in messages:
        label = msg.timestamp.strftime("%H:00")
        bucket = hourly_buckets.get(label)
        if not bucket:
            continue
        if msg.sender == "USER":
            bucket["questions"] += 1
        else:
            bucket["responses"] += 1
            if msg.processing_duration is not None:
                bucket["_lat_sum"] += msg.processing_duration
                bucket["_lat_count"] += 1

    timeline = []
    for bucket in hourly_buckets.values():
        avg_lat = (
            round(bucket["_lat_sum"] / bucket["_lat_count"], 3)
            if bucket["_lat_count"] > 0
            else 0.0
        )
        timeline.append(
            {
                "hour": bucket["hour"],
                "questions": bucket["questions"],
                "responses": bucket["responses"],
                "avg_latency": avg_lat,
            }
        )

    lang_counts = (
        db.query(Message.language, func.count(Message.id))
        .filter(Message.sender == "USER")
        .group_by(Message.language)
        .all()
    )
    audio_status_counts = (
        db.query(AudioRecord.processing_status, func.count(AudioRecord.id))
        .group_by(AudioRecord.processing_status)
        .all()
    )

    return {
        "timeline_24h": timeline,
        "language_breakdown": [
            {"language": (lang or "en").upper(), "count": count} for lang, count in lang_counts
        ],
        "audio_status_breakdown": [
            {"status": st, "count": count} for st, count in audio_status_counts
        ],
    }
