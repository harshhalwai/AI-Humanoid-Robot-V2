"""Pydantic schemas for Conversations, Messages, Audio, Dashboard, and Settings."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    device_id: str
    sender: str
    message_text: str
    language: str
    timestamp: datetime
    processing_status: str
    processing_duration: Optional[float]
    audio_status: str
    response_id: Optional[str]

    model_config = {"from_attributes": True}


class ConversationResponse(BaseModel):
    id: int
    device_id: str
    session_id: str
    started_at: datetime
    ended_at: Optional[datetime]
    language: str
    status: str
    message_count: int = 0
    last_message_preview: Optional[str] = None

    model_config = {"from_attributes": True}


class ConversationDetailResponse(ConversationResponse):
    messages: list[MessageResponse] = []


class AudioRecordResponse(BaseModel):
    id: int
    audio_id: str
    device_id: str
    conversation_id: Optional[int]
    response_id: Optional[str]
    audio_type: str
    audio_format: str
    sample_rate: int
    channels: int
    duration: float
    byte_size: int
    processing_status: str
    created_at: datetime
    expires_at: Optional[datetime]
    has_file: bool = False

    model_config = {"from_attributes": True}


class AudioUploadResponse(BaseModel):
    audio_id: str
    conversation_id: int
    session_id: str
    response_id: str
    recognized_text: str
    language: str
    ai_response_text: str
    audio_status: str
    output_audio_id: str
    processing_duration_sec: float


class SystemLogResponse(BaseModel):
    id: int
    device_id: Optional[str]
    log_level: str
    event_type: str
    message: str
    metadata_json: Optional[str]
    timestamp: datetime

    model_config = {"from_attributes": True}


class DashboardOverviewResponse(BaseModel):
    server_status: str
    environment: str
    uptime_seconds: float
    connected_devices: int
    total_devices: int
    simulator_devices_online: int
    total_conversations: int
    questions_processed: int
    ai_responses_generated: int
    avg_processing_duration_sec: float
    current_operating_mode: str
    last_communication: Optional[datetime]
    gemini_configured: bool


class SettingsPayload(BaseModel):
    robot_system_prompt: str = Field(..., min_length=10, max_length=4000)
    stt_provider: Literal["auto", "gemini", "google_cloud", "speech_recognition"] = "auto"
    tts_provider: Literal["edge"] = "edge"
    tts_voice_en: str = Field(..., min_length=3, max_length=100)
    tts_voice_hi: str = Field(..., min_length=3, max_length=100)
    tts_speaking_rate: str = Field(default="+0%", pattern=r"^[+-]\d{1,3}%$")
    audio_retention_enabled: bool = True
    audio_retention_seconds: int = Field(default=900, ge=60, le=86400)
    operating_mode: Literal["CONTINUOUS_HALF_DUPLEX", "MANUAL_TRIGGER", "STANDBY"] = "CONTINUOUS_HALF_DUPLEX"


class SettingsResponse(SettingsPayload):
    gemini_model: str
    gemini_configured: bool
    stt_providers_available: list[str]
    tts_output_sample_rate: int
    extra_info: dict[str, Any] = {}


class AuthLoginRequest(BaseModel):
    username: str
    password: str


class AuthLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    expires_in_hours: int
