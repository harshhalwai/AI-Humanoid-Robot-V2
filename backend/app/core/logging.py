"""Structured logging and real-time SystemLog persistence + broadcast helper."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.system_log import SystemLog


def setup_logging() -> logging.Logger:
    """Configure application-wide structured console logging."""
    settings = get_settings()
    level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )
    # Reduce noisy third-party loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    return logging.getLogger("ai_robot_v2")


logger = setup_logging()


def create_system_log(
    db: Session,
    log_level: str,
    event_type: str,
    message: str,
    device_id: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> SystemLog:
    """Persist a structured SystemLog record to the database."""
    entry = SystemLog(
        device_id=device_id,
        log_level=log_level.upper(),
        event_type=event_type.upper(),
        message=message,
        metadata_json=json.dumps(metadata) if metadata else None,
        timestamp=datetime.now(timezone.utc),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    py_level = getattr(logging, log_level.upper(), logging.INFO)
    prefix = f"[{device_id}] " if device_id else ""
    logger.log(py_level, "%s[%s] %s", prefix, event_type.upper(), message)
    return entry
