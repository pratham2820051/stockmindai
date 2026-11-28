from typing import Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_seller
from app.database.session import get_db
from app.models.assistant import AssistantConversation
from app.models.dashboard import SavedDashboard
from app.models.user import User
from app.schemas.dashboard import (
    DashboardChatRequest,
    DashboardFilters,
    DashboardSpec,
    HydrateDashboardRequest,
    SaveDashboardRequest,
    UpdateDashboardRequest,
)
from app.services.copilot_service import handle_copilot_chat, transcribe_audio_file
from app.services.dashboard_agent import handle_dashboard_chat
from app.services.dashboard_analytics_service import hydrate_dashboard_spec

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


@router.post("/dashboard-chat")
async def copilot_dashboard_chat(
    payload: DashboardChatRequest,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    return await handle_dashboard_chat(
        db=db,
        user_id=seller.id,
        message=payload.message,
        language=payload.language,
        conversation_id=payload.conversation_id,
        current_dashboard=payload.current_dashboard,
    )


@router.post("/dashboards/hydrate")
def hydrate_dashboard(
    payload: HydrateDashboardRequest,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    return hydrate_dashboard_spec(db=db, spec=payload.spec, override_filters=payload.filters)


def _serialize_saved_dashboard(d: SavedDashboard) -> dict:
    return {
        "id": d.id,
        "name": d.name,
        "description": d.description,
        "spec": d.spec_json,
        "filters": d.filters_json,
        "conversation_id": d.conversation_id,
        "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(),
    }


@router.get("/dashboards")
def list_saved_dashboards(seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    rows = (
        db.query(SavedDashboard)
        .filter(SavedDashboard.user_id == seller.id)
        .order_by(desc(SavedDashboard.updated_at))
        .limit(50)
        .all()
    )
    return [_serialize_saved_dashboard(d) for d in rows]


@router.post("/dashboards", status_code=201)
def create_saved_dashboard(
    payload: SaveDashboardRequest,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = SavedDashboard(
        user_id=seller.id,
        conversation_id=payload.conversation_id,
        name=payload.name,
        description=payload.description,
        spec_json=payload.spec.model_dump(),
        filters_json=payload.spec.filters.model_dump(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_saved_dashboard(row)


@router.get("/dashboards/{dashboard_id}")
def get_saved_dashboard(
    dashboard_id: int,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SavedDashboard)
        .filter(SavedDashboard.id == dashboard_id, SavedDashboard.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Saved dashboard not found")

    spec = DashboardSpec.model_validate(row.spec_json)
    filters = DashboardFilters.model_validate(row.filters_json) if row.filters_json else spec.filters
    hydrated = hydrate_dashboard_spec(db=db, spec=spec, override_filters=filters)
    return {
        **_serialize_saved_dashboard(row),
        "hydrated": hydrated,
    }


@router.patch("/dashboards/{dashboard_id}")
def update_saved_dashboard(
    dashboard_id: int,
    payload: UpdateDashboardRequest,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SavedDashboard)
        .filter(SavedDashboard.id == dashboard_id, SavedDashboard.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Saved dashboard not found")
    if payload.name is not None:
        row.name = payload.name
    if payload.description is not None:
        row.description = payload.description
    if payload.spec is not None:
        row.spec_json = payload.spec.model_dump()
        row.filters_json = payload.spec.filters.model_dump()
    db.commit()
    db.refresh(row)
    return _serialize_saved_dashboard(row)


@router.post("/dashboards/{dashboard_id}/duplicate", status_code=201)
def duplicate_saved_dashboard(
    dashboard_id: int,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SavedDashboard)
        .filter(SavedDashboard.id == dashboard_id, SavedDashboard.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Saved dashboard not found")
    copy = SavedDashboard(
        user_id=seller.id,
        conversation_id=row.conversation_id,
        name=f"{row.name} (Copy)"[:160],
        description=row.description,
        spec_json=row.spec_json,
        filters_json=row.filters_json,
    )
    db.add(copy)
    db.commit()
    db.refresh(copy)
    return _serialize_saved_dashboard(copy)


@router.delete("/dashboards/{dashboard_id}")
def delete_saved_dashboard(
    dashboard_id: int,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(SavedDashboard)
        .filter(SavedDashboard.id == dashboard_id, SavedDashboard.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Saved dashboard not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": dashboard_id}
