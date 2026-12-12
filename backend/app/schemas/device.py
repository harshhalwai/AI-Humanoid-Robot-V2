"""Pydantic schemas for Device registration, heartbeats, and telemetry."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class DeviceRegisterRequest(BaseModel):
    device_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    device_name: str = Field(..., min_length=2, max_length=128)
    device_type: Literal["esp32", "simulator"] = "esp32"
    firmware_version: str = Field(default="2.0.0", max_length=64)
    ip_address: Optional[str] = Field(default=None, max_length=64)
    wifi_signal: Optional[int] = Field(default=None, ge=-120, le=0)
    battery_level: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    rotate_token: bool = False


class DeviceRegisterResponse(BaseModel):
    device_id: str
    device_name: str
    device_type: str
    api_token: str
    connection_status: str
    message: str


class DeviceHeartbeatRequest(BaseModel):
    ip_address: Optional[str] = Field(default=None, max_length=64)
    firmware_version: Optional[str] = Field(default=None, max_length=64)
    wifi_signal: Optional[int] = Field(default=None, ge=-120, le=0)
    battery_level: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    rotate_token: bool = False
    operating_state: Optional[Literal["LISTENING", "PROCESSING", "SPEAKING", "IDLE"]] = None


class DeviceDisconnectRequest(BaseModel):
    reason: Optional[str] = Field(default="Graceful disconnect", max_length=256)


class DeviceResponse(BaseModel):
    id: int
    device_id: str
    device_name: str
    device_type: str
    firmware_version: str
    ip_address: Optional[str]
    connection_status: str
    operating_state: str
    last_heartbeat: Optional[datetime]
    connected_at: Optional[datetime]
    wifi_signal: Optional[int]
    battery_level: Optional[float]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
