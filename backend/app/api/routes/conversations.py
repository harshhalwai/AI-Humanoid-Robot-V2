"""Conversation and message history routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import require_dashboard_auth
from app.models.conversation import Conversation
from app.models.message import Message
from app.schemas.conversation import (
    ConversationDetailResponse,
    ConversationResponse,
    MessageResponse,
)

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    device_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> list[ConversationResponse]:
    """List recent voice conversation sessions with message counts and previews."""
    query = db.query(Conversation)
    if device_id:
        query = query.filter(Conversation.device_id == device_id)
    convs = query.order_by(Conversation.started_at.desc()).offset(offset).limit(limit).all()

    results: list[ConversationResponse] = []
    for c in convs:
        count = db.query(func.count(Message.id)).filter(Message.conversation_id == c.id).scalar() or 0
        last_msg = (
            db.query(Message)
            .filter(Message.conversation_id == c.id)
            .order_by(Message.id.desc())
            .first()
        )
        results.append(
            ConversationResponse(
                id=c.id,
                device_id=c.device_id,
                session_id=c.session_id,
                started_at=c.started_at,
                ended_at=c.ended_at,
                language=c.language,
                status=c.status,
                message_count=count,
                last_message_preview=last_msg.message_text[:120] if last_msg else None,
            )
        )
    return results


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> ConversationDetailResponse:
    """Get conversation metadata and ordered transcript messages."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.id.asc())
        .all()
    )
    return ConversationDetailResponse(
        id=conv.id,
        device_id=conv.device_id,
        session_id=conv.session_id,
        started_at=conv.started_at,
        ended_at=conv.ended_at,
        language=conv.language,
        status=conv.status,
        message_count=len(msgs),
        last_message_preview=msgs[-1].message_text[:120] if msgs else None,
        messages=[MessageResponse.model_validate(m) for m in msgs],
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
def get_conversation_messages(
    conversation_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_dashboard_auth),
) -> list[Message]:
    """Return ordered messages for a specific conversation."""
    conv = db.query(Conversation).filter(Conversation.id == conversation_id).first()
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return (
        db.query(Message)
        .filter(Message.conversation_id == conversation_id)
        .order_by(Message.id.asc())
        .all()
    )
