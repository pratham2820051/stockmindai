from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import require_seller
from app.database.session import get_db
from app.models.phase5 import MarketingCampaign
from app.models.user import User
from app.services.marketing_service import generate_campaign, get_inventory_aware_suggestions

router = APIRouter(prefix="/seller/marketing", tags=["seller-marketing"])


class CampaignGenerateIn(BaseModel):
    product_id: Optional[int] = None
    campaign_type: str = Field(default="instagram_promotion")
    channel: str = Field(default="instagram")
    objective: str = Field(default="Drive conversions")
    target_audience: str = Field(default="Indian D2C fashion shoppers")
    language: str = Field(default="en", pattern="^(en|hi|kn)$")
    tone: str = Field(default="warm_modern")
    discount_text: str = ""


class CampaignUpdateIn(BaseModel):
    headline: Optional[str] = None
    short_description: Optional[str] = None
    long_description: Optional[str] = None
    cta: Optional[str] = None
    whatsapp_message: Optional[str] = None
    email_subject: Optional[str] = None
    email_body: Optional[str] = None
    status: Optional[str] = Field(default=None, pattern="^(draft|saved|published_manual)$")


def _serialize_campaign(c: MarketingCampaign) -> dict:
    return {
        "id": c.id,
        "product_id": c.product_id,
        "campaign_type": c.campaign_type,
        "channel": c.channel,
        "objective": c.objective,
        "target_audience": c.target_audience,
        "language": c.language,
        "tone": c.tone,
        "discount_text": c.discount_text,
        "headline": c.headline,
        "short_description": c.short_description,
        "long_description": c.long_description,
        "cta": c.cta,
        "captions": c.captions_json,
        "hashtags": c.hashtags_json,
        "email_subject": c.email_subject,
        "email_body": c.email_body,
        "whatsapp_message": c.whatsapp_message,
        "image_url": c.image_url,
        "status": c.status,
        "created_at": c.created_at.isoformat(),
    }


@router.get("/suggestions")
def marketing_suggestions(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    return {"suggestions": get_inventory_aware_suggestions(db)}


@router.get("/campaigns")
def list_campaigns(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    rows = db.query(MarketingCampaign).order_by(desc(MarketingCampaign.created_at)).limit(30).all()
    return [_serialize_campaign(c) for c in rows]


@router.post("/campaigns/generate")
async def create_generated_campaign(
    payload: CampaignGenerateIn,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        camp = await generate_campaign(
            db=db,
            product_id=payload.product_id,
            campaign_type=payload.campaign_type,
            channel=payload.channel,
            objective=payload.objective,
            target_audience=payload.target_audience,
            language=payload.language,
            tone=payload.tone,
            discount_text=payload.discount_text,
        )
        return _serialize_campaign(camp)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.patch("/campaigns/{campaign_id}")
def update_campaign(
    campaign_id: int,
    payload: CampaignUpdateIn,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    camp = db.query(MarketingCampaign).filter(MarketingCampaign.id == campaign_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(camp, k, v)
    db.commit()
    db.refresh(camp)
    return _serialize_campaign(camp)


@router.post("/campaigns/{campaign_id}/duplicate")
def duplicate_campaign(
    campaign_id: int,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    src = db.query(MarketingCampaign).filter(MarketingCampaign.id == campaign_id).first()
    if not src:
        raise HTTPException(status_code=404, detail="Campaign not found")
    dup = MarketingCampaign(
        product_id=src.product_id,
        campaign_type=src.campaign_type,
        channel=src.channel,
        objective=src.objective,
        target_audience=src.target_audience,
        language=src.language,
        tone=src.tone,
        discount_text=src.discount_text,
        headline=f"{src.headline} (Copy)"[:240],
        short_description=src.short_description,
        long_description=src.long_description,
        cta=src.cta,
        captions_json=src.captions_json,
        hashtags_json=src.hashtags_json,
        email_subject=src.email_subject,
        email_body=src.email_body,
        whatsapp_message=src.whatsapp_message,
        image_url=src.image_url,
        status="draft",
    )
    db.add(dup)
    db.commit()
    db.refresh(dup)
    return _serialize_campaign(dup)
