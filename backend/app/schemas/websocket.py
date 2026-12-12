"""Pydantic schemas for WebSocket messages (Device and Dashboard protocols)."""

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class DeviceAudioStartMsg(BaseModel):
    type: Literal["audio_start"]
    session_id: str = Field(..., min_length=1, max_length=128)
    stream_id: str = Field(..., min_length=1, max_length=128)
    audio_format: str = "pcm_s16le"
    sample_rate: int = Field(default=16000, ge=8000, le=48000)
    bit_depth: int = Field(default=16, ge=8, le=32)
    channels: int = Field(default=1, ge=1, le=2)


class DeviceAudioEndMsg(BaseModel):
    type: Literal["audio_end"]
    session_id: str
    stream_id: str
    total_chunks: int = Field(..., ge=0)
    total_bytes: int = Field(..., ge=0)


class DeviceTextPromptMsg(BaseModel):
    """Used by simulator or text-assisted testing to submit a documented test transcript."""

    type: Literal["text_input"]
    session_id: str = Field(..., min_length=1, max_length=128)
    text: str = Field(..., min_length=1, max_length=2000)
    language: Optional[str] = None


class DevicePlaybackStatusMsg(BaseModel):
    type: Literal["playback_status"]
    response_id: str
    status: Literal["received", "playing", "completed", "failed"]
    detail: Optional[str] = None


class DeviceHeartbeatMsg(BaseModel):
    type: Literal["heartbeat"]
    wifi_signal: Optional[int] = Field(default=None, ge=-120, le=0)
    battery_level: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    firmware_version: Optional[str] = None
    operating_state: Optional[Literal["LISTENING", "PROCESSING", "SPEAKING", "IDLE"]] = None


class DashboardEvent(BaseModel):
    event: str
    timestamp: str
    device_id: Optional[str] = None
    data: dict[str, Any] = {}
