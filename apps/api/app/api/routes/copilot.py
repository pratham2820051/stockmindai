from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_seller
from app.database.session import get_db
from app.models.assistant import AssistantConversation
from app.models.user import User
from app.services.copilot_service import handle_copilot_chat, transcribe_audio_file

router = APIRouter(prefix="/copilot", tags=["copilot"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    language: str = Field(default="en", pattern="^(en|hi|kn)$")
    conversation_id: Optional[int] = None


@router.post("/chat")
async def copilot_chat(
    payload: ChatRequest,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    return await handle_copilot_chat(
        db=db,
        user_id=seller.id,
        message=payload.message,
        language=payload.language,
        conversation_id=payload.conversation_id,
    )


@router.post("/transcribe")
async def copilot_transcribe(
    audio: UploadFile = File(...),
    language: str = Form(default="en"),
    _seller: User = Depends(require_seller),
):
    content = await audio.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio recording too large (max 10 MB)")
    return await transcribe_audio_file(content, audio.filename or "audio.webm", language=language)


@router.get("/conversations")
def list_conversations(seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    convs = (
        db.query(AssistantConversation)
        .options(joinedload(AssistantConversation.messages))
        .filter(AssistantConversation.user_id == seller.id)
        .order_by(desc(AssistantConversation.created_at))
        .limit(20)
        .all()
    )
    return [
        {
            "id": c.id,
            "title": c.title,
            "language": c.language,
            "created_at": c.created_at.isoformat(),
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "language": m.language,
                    "tool_calls": m.tool_calls_json,
                    "data_cards": m.data_cards_json,
                    "created_at": m.created_at.isoformat(),
                }
                for m in sorted(c.messages, key=lambda x: x.id)
            ],
        }
        for c in convs
    ]
