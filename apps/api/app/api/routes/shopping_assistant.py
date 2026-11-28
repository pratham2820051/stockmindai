from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_cart_session_id, get_current_user_optional
from app.database.session import get_db
from app.models.user import User
from app.services.copilot_service import transcribe_audio_file
from app.services.shopping_assistant_service import handle_shopping_chat

router = APIRouter(prefix="/shopping-assistant", tags=["shopping-assistant"])


class ShoppingChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    language: str = Field(default="en", pattern="^(en|hi|kn)$")
    conversation_id: Optional[int] = None


@router.post("/chat")
async def shopping_chat(
    payload: ShoppingChatIn,
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    return await handle_shopping_chat(
        db=db,
        message=payload.message,
        language=payload.language,
        user_id=user.id if user else None,
        session_id=session_id,
        conversation_id=payload.conversation_id,
    )


@router.post("/transcribe")
async def shopping_transcribe(
    audio: UploadFile = File(...),
    language: str = Form(default="en"),
):
    content = await audio.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio recording too large (max 10 MB)")
    return await transcribe_audio_file(content, audio.filename or "audio.webm", language=language)
