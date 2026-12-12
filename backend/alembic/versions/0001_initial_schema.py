"""Initial database schema for AI Humanoid Robot V2.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-12
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "devices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("device_name", sa.String(length=128), nullable=False),
        sa.Column("api_token_hash", sa.String(length=128), nullable=False),
        sa.Column("device_type", sa.String(length=32), nullable=False, server_default="esp32"),
        sa.Column("firmware_version", sa.String(length=64), nullable=False, server_default="unknown"),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("connection_status", sa.String(length=32), nullable=False, server_default="OFFLINE"),
        sa.Column("operating_state", sa.String(length=32), nullable=False, server_default="IDLE"),
        sa.Column("last_heartbeat", sa.DateTime(timezone=True), nullable=True),
        sa.Column("connected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("wifi_signal", sa.Integer(), nullable=True),
        sa.Column("battery_level", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_devices_id", "devices", ["id"], unique=False)
    op.create_index("ix_devices_device_id", "devices", ["device_id"], unique=True)
    op.create_index("ix_devices_connection_status", "devices", ["connection_status"], unique=False)

    op.create_table(
        "conversations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="en"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="ACTIVE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_conversations_id", "conversations", ["id"], unique=False)
    op.create_index("ix_conversations_device_id", "conversations", ["device_id"], unique=False)
    op.create_index("ix_conversations_session_id", "conversations", ["session_id"], unique=True)

    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("sender", sa.String(length=16), nullable=False),
        sa.Column("message_text", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="en"),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="COMPLETED"),
        sa.Column("processing_duration", sa.Float(), nullable=True),
        sa.Column("audio_status", sa.String(length=32), nullable=False, server_default="NONE"),
        sa.Column("response_id", sa.String(length=128), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_messages_id", "messages", ["id"], unique=False)
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"], unique=False)
    op.create_index("ix_messages_device_id", "messages", ["device_id"], unique=False)
    op.create_index("ix_messages_timestamp", "messages", ["timestamp"], unique=False)
    op.create_index("ix_messages_response_id", "messages", ["response_id"], unique=True)

    op.create_table(
        "audio_records",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("audio_id", sa.String(length=128), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("response_id", sa.String(length=128), nullable=True),
        sa.Column("audio_type", sa.String(length=32), nullable=False),
        sa.Column("audio_format", sa.String(length=32), nullable=False),
        sa.Column("sample_rate", sa.Integer(), nullable=False, server_default="16000"),
        sa.Column("channels", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("duration", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("storage_reference", sa.String(length=512), nullable=True),
        sa.Column("processing_status", sa.String(length=32), nullable=False, server_default="RECEIVED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audio_records_id", "audio_records", ["id"], unique=False)
    op.create_index("ix_audio_records_audio_id", "audio_records", ["audio_id"], unique=True)
    op.create_index("ix_audio_records_device_id", "audio_records", ["device_id"], unique=False)
    op.create_index("ix_audio_records_conversation_id", "audio_records", ["conversation_id"], unique=False)
    op.create_index("ix_audio_records_response_id", "audio_records", ["response_id"], unique=False)
    op.create_index("ix_audio_records_created_at", "audio_records", ["created_at"], unique=False)

    op.create_table(
        "system_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.String(length=64), nullable=True),
        sa.Column("log_level", sa.String(length=16), nullable=False, server_default="INFO"),
        sa.Column("event_type", sa.String(length=32), nullable=False, server_default="SYSTEM"),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("metadata_json", sa.Text(), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_system_logs_id", "system_logs", ["id"], unique=False)
    op.create_index("ix_system_logs_device_id", "system_logs", ["device_id"], unique=False)
    op.create_index("ix_system_logs_log_level", "system_logs", ["log_level"], unique=False)
    op.create_index("ix_system_logs_event_type", "system_logs", ["event_type"], unique=False)
    op.create_index("ix_system_logs_timestamp", "system_logs", ["timestamp"], unique=False)

    op.create_table(
        "system_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_system_settings_key", "system_settings", ["key"], unique=True)


def downgrade() -> None:
    op.drop_table("system_settings")
    op.drop_table("system_logs")
    op.drop_table("audio_records")
    op.drop_table("messages")
    op.drop_table("conversations")
    op.drop_table("devices")
