"""Device registration, telemetry, heartbeat, and disconnect routes."""

import hmac
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.logging import create_system_log
from app.core.security import (
    generate_device_token,
    hash_device_token,
    verify_dashboard_credentials,
)
from app.core.websocket_manager import ws_manager
from app.database import get_db
from app.dependencies import extract_bearer, rate_limit_guard, require_dashboard_auth, require_device_auth
from app.models.device import Device
from app.schemas.device import (
    DeviceDisconnectRequest,
    DeviceHeartbeatRequest,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    DeviceResponse,
)

router = APIRouter(prefix="/api/devices", tags=["Devices"])


@router.get("", response_model=list[DeviceResponse])
def list_devices(
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> list[Device]:
    """List all registered ESP32 and simulator devices."""
    return db.query(Device).order_by(Device.updated_at.desc()).all()


@router.get("/{device_id}", response_model=DeviceResponse)
def get_device(
    device_id: str,
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> Device:
    """Get detailed telemetry for a single device."""
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")
    return device


@router.post("/register", response_model=DeviceRegisterResponse, dependencies=[Depends(rate_limit_guard)])
async def register_device(
    payload: DeviceRegisterRequest,
    request: Request,
    response: Response,
    authorization: Optional[str] = Header(default=None),
    x_dashboard_key: Optional[str] = Header(default=None),
    x_bootstrap_secret: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> DeviceRegisterResponse:
    """Register a new robot controller or rotate its API token (never returns stored hash)."""
    settings = get_settings()
    bearer = extract_bearer(authorization)
    dashboard_user = verify_dashboard_credentials(bearer, x_dashboard_key)
    bootstrap_ok = bool(
        x_bootstrap_secret and hmac.compare_digest(x_bootstrap_secret, settings.DEVICE_AUTH_SECRET)
    )
    if not dashboard_user and not bootstrap_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Dashboard authentication or bootstrap secret required to register a device.",
        )

    device = db.query(Device).filter(Device.device_id == payload.device_id).first()
    if device and not payload.rotate_token:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Device '{payload.device_id}' is already registered. Enable rotate_token to issue a new token.",
        )

    raw_token = generate_device_token()
    token_hash = hash_device_token(raw_token)
    now = datetime.now(timezone.utc)
    client_ip = payload.ip_address or (request.client.host if request.client else None)

    if device:
        device.device_name = payload.device_name
        device.device_type = payload.device_type
        device.firmware_version = payload.firmware_version
        device.ip_address = client_ip
        device.api_token_hash = token_hash
        device.wifi_signal = payload.wifi_signal
        device.battery_level = payload.battery_level
        device.updated_at = now
        action_msg = f"Device {payload.device_id} ({payload.device_type}) re-registered and token rotated."
        response.status_code = status.HTTP_200_OK
    else:
        device = Device(
            device_id=payload.device_id,
            device_name=payload.device_name,
            device_type=payload.device_type,
            api_token_hash=token_hash,
            firmware_version=payload.firmware_version,
            ip_address=client_ip,
            connection_status="OFFLINE",
            operating_state="IDLE",
            wifi_signal=payload.wifi_signal,
            battery_level=payload.battery_level,
            created_at=now,
            updated_at=now,
        )
        db.add(device)
        action_msg = f"Device {payload.device_id} ({payload.device_type}) registered."
        response.status_code = status.HTTP_201_CREATED

    db.commit()
    db.refresh(device)

    log_entry = create_system_log(
        db=db,
        log_level="INFO",
        event_type="DEVICE",
        message=action_msg,
        device_id=device.device_id,
        metadata={"device_type": device.device_type, "firmware": device.firmware_version},
    )
    await ws_manager.broadcast_dashboard(
        event="DEVICE_REGISTERED",
        device_id=device.device_id,
        data={
            "device": DeviceResponse.model_validate(device).model_dump(mode="json"),
            "log": {
                "id": log_entry.id,
                "device_id": log_entry.device_id,
                "log_level": log_entry.log_level,
                "event_type": log_entry.event_type,
                "message": log_entry.message,
                "timestamp": log_entry.timestamp.isoformat(),
            },
        },
    )

    return DeviceRegisterResponse(
        device_id=device.device_id,
        device_name=device.device_name,
        device_type=device.device_type,
        api_token=raw_token,
        connection_status=device.connection_status,
        message=action_msg,
    )


@router.post("/{device_id}/heartbeat", response_model=DeviceResponse)
async def device_heartbeat(
    device_id: str,
    payload: DeviceHeartbeatRequest,
    request: Request,
    device: Device = Depends(require_device_auth),
    db: Session = Depends(get_db),
) -> Device:
    """Update device heartbeat, Wi-Fi RSSI, battery, and operating state."""
    now = datetime.now(timezone.utc)
    was_offline = device.connection_status != "ONLINE"
    device.connection_status = "ONLINE"
    device.last_heartbeat = now
    if was_offline and device.connected_at is None:
        device.connected_at = now
    if payload.ip_address or (request.client and not device.ip_address):
        device.ip_address = payload.ip_address or request.client.host
    if payload.firmware_version:
        device.firmware_version = payload.firmware_version
    if payload.wifi_signal is not None:
        device.wifi_signal = payload.wifi_signal
    if payload.battery_level is not None:
        device.battery_level = payload.battery_level
    if payload.operating_state:
        device.operating_state = payload.operating_state
    device.updated_at = now
    db.commit()
    db.refresh(device)

    await ws_manager.broadcast_dashboard(
        event="DEVICE_HEARTBEAT",
        device_id=device.device_id,
        data={"device": DeviceResponse.model_validate(device).model_dump(mode="json")},
    )
    return device


@router.post("/{device_id}/disconnect", response_model=DeviceResponse)
async def device_disconnect(
    device_id: str,
    payload: Optional[DeviceDisconnectRequest] = None,
    authorization: Optional[str] = Header(default=None),
    x_device_token: Optional[str] = Header(default=None),
    x_dashboard_key: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Device:
    """Mark a device OFFLINE (callable by the device itself or a dashboard admin)."""
    device = db.query(Device).filter(Device.device_id == device_id).first()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")

    bearer = extract_bearer(authorization)
    is_admin = verify_dashboard_credentials(bearer, x_dashboard_key) is not None
    if not is_admin:
        # Must authenticate as this device
        require_device_auth(
            device_id=device_id,
            authorization=authorization,
            x_device_token=x_device_token,
            db=db,
        )

    device.connection_status = "OFFLINE"
    device.operating_state = "IDLE"
    device.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(device)

    await ws_manager.disconnect_device(device.device_id)

    reason = payload.reason if payload and payload.reason else "Graceful disconnect"
    log_entry = create_system_log(
        db=db,
        log_level="WARNING",
        event_type="CONNECTION",
        message=f"Device {device.device_id} disconnected ({reason}).",
        device_id=device.device_id,
    )
    await ws_manager.broadcast_dashboard(
        event="DEVICE_DISCONNECTED",
        device_id=device.device_id,
        data={
            "device": DeviceResponse.model_validate(device).model_dump(mode="json"),
            "reason": reason,
            "log": {
                "id": log_entry.id,
                "device_id": log_entry.device_id,
                "log_level": log_entry.log_level,
                "event_type": log_entry.event_type,
                "message": log_entry.message,
                "timestamp": log_entry.timestamp.isoformat(),
            },
        },
    )
    return device
