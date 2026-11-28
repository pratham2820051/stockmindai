import json
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.catalog import Product
from app.models.phase5 import MarketingCampaign
from app.services.analytics_service import get_bottom_products, get_top_products
from app.services.recommendation_service import FALLBACK_IMG


def get_inventory_aware_suggestions(db: Session) -> List[Dict[str, Any]]:
    slow = [p for p in get_bottom_products(db, limit=5) if p["stock_quantity"] > 0]
    top = [p for p in get_top_products(db, limit=5) if p["stock_quantity"] > 0]
    suggestions: List[Dict[str, Any]] = []
    if slow:
        suggestions.append(
            {
                "product_id": slow[0]["product_id"],
                "name": slow[0]["name"],
                "recommended_campaign_type": "clearance_campaign",
                "reason": f"Slow-moving SKU ({slow[0]['units_sold']} sold, {slow[0]['stock_quantity']} in stock) — ideal for clearance.",
            }
        )
    if top:
        suggestions.append(
            {
                "product_id": top[0]["product_id"],
                "name": top[0]["name"],
                "recommended_campaign_type": "instagram_promotion",
                "reason": f"Best-selling hero SKU ({top[0]['units_sold']} units sold) — ideal for featured social promotion.",
            }
        )
    return suggestions


async def generate_campaign(
    db: Session,
    product_id: Optional[int],
    campaign_type: str,
    channel: str,
    objective: str,
    target_audience: str,
    language: str,
    tone: str,
    discount_text: str,
) -> MarketingCampaign:
    product: Optional[Product] = None
    if product_id:
        product = (
            db.query(Product)
            .options(joinedload(Product.category), joinedload(Product.images))
            .filter(Product.id == product_id, Product.is_active == True)
            .first()
        )
        if not product:
            raise ValueError("Selected product not found")
        if product.stock_quantity <= 0:
            raise ValueError("Cannot promote an out-of-stock product")

    prod_name = product.name if product else "StockMind Handloom Collection"
    prod_price = f"₹{float(product.price):,.0f}" if product else "₹999+"
    prod_img = (
        sorted(product.images, key=lambda i: i.sort_order)[0].url
        if (product and product.images)
        else FALLBACK_IMG
    )

    generated: Optional[Dict[str, Any]] = None
    settings = get_settings()
    if settings.GROQ_API_KEY:
        try:
            lang_name = {"en": "English", "hi": "Hindi", "kn": "Kannada"}.get(language, "English")
            prompt = (
                f"Create an authentic D2C marketing campaign in {lang_name} as JSON with keys: "
                "headline, short_description, long_description, cta, captions (list of 2 strings), "
                "hashtags (list of 5 strings), email_subject, email_body, whatsapp_message. "
                f"Product: {prod_name} ({prod_price}). Campaign type: {campaign_type}. Channel: {channel}. "
                f"Objective: {objective}. Audience: {target_audience}. Tone: {tone}. Discount: {discount_text or 'None'}. "
                "Return ONLY valid JSON."
            )
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json={
                        "model": settings.GROQ_LLM_MODEL,
                        "messages": [{"role": "user", "content": prompt}],
                        "response_format": {"type": "json_object"},
                    },
                )
                resp.raise_for_status()
                generated = json.loads(resp.json()["choices"][0]["message"]["content"])
        except Exception:
            generated = None

    if not generated:
        disc_badge = f" — {discount_text}" if discount_text else ""
        if language == "hi":
            generated = {
                "headline": f"{prod_name}{disc_badge}",
                "short_description": f"{target_audience} के लिए खास {prod_name} अब सिर्फ {prod_price} में।",
                "long_description": f"हमारे नवीनतम {prod_name} कलेक्शन के साथ अपने स्टाइल को निखारें। सीमित स्टॉक उपलब्ध है!",
                "cta": "अभी खरीदें",
                "captions": [
                    f"नया स्टाइल, देसी कारीगरी ✨ {prod_name} ({prod_price}){disc_badge}",
                    f"सीमित समय का ऑफर! आज ही अपना पसंदीदा {prod_name} ऑर्डर करें।",
                ],
                "hashtags": ["#StockMindAI", "#IndianD2C", "#HandloomStyle", "#FestiveEdit", "#MadeInIndia"],
                "email_subject": f"आपके लिए खास: {prod_name}{disc_badge}",
                "email_body": f"नमस्ते,\n\n{prod_name} ({prod_price}) अब हमारे स्टोर पर उपलब्ध है। {discount_text}\n\nअभी देखें!",
                "whatsapp_message": f"✨ *{prod_name}* सिर्फ {prod_price} में! {discount_text} आज ही ऑर्डर करें।",
            }
        elif language == "kn":
            generated = {
                "headline": f"{prod_name}{disc_badge}",
                "short_description": f"{target_audience} ಗಾಗಿ ವಿಶೇಷ {prod_name} ಈಗ ಕೇವಲ {prod_price} ಕ್ಕೆ ಲಭ್ಯವಿದೆ.",
                "long_description": f"ನಮ್ಮ ವಿಶೇಷ {prod_name} ಸಂಗ್ರಹವನ್ನು ಇಂದೇ ನೋಡಿ. ಸೀಮಿತ ಸ್ಟಾಕ್ ಮಾತ್ರ ಲಭ್ಯವಿದೆ!",
                "cta": "ಈಗಲೇ ಖರೀದಿಸಿ",
                "captions": [
                    f"ಭಾರತೀಯ ಶೈಲಿ ✨ {prod_name} ({prod_price}){disc_badge}",
                    f"ವಿಶೇಷ ಕೊಡುಗೆ! ಇಂದೇ {prod_name} ಆರ್ಡರ್ ಮಾಡಿ.",
                ],
                "hashtags": ["#StockMindAI", "#IndianD2C", "#BengaluruStyle", "#Handloom", "#MadeInIndia"],
                "email_subject": f"ವಿಶೇಷ ಕೊಡುಗೆ: {prod_name}{disc_badge}",
                "email_body": f"ನಮಸ್ಕಾರ,\n\n{prod_name} ({prod_price}) ಈಗ ಸ್ಟಾಕ್‌ನಲ್ಲಿ ಲಭ್ಯವಿದೆ. {discount_text}\n\nಈಗಲೇ ಆರ್ಡರ್ ಮಾಡಿ!",
                "whatsapp_message": f"✨ *{prod_name}* ಕೇವಲ {prod_price} ಕ್ಕೆ! {discount_text} ಈಗಲೇ ಆರ್ಡರ್ ಮಾಡಿ.",
            }
        else:
            generated = {
                "headline": f"{prod_name}{disc_badge}",
                "short_description": f"Crafted for {target_audience} — {prod_name} at {prod_price}.",
                "long_description": (
                    f"Elevate your everyday wardrobe with {prod_name}. Breathable natural fibers, "
                    f"artisanal finish, and ready-to-ship stock{f' with {discount_text}' if discount_text else ''}."
                ),
                "cta": "Shop Now",
                "captions": [
                    f"Timeless Indian craft meets everyday comfort ✨ {prod_name} ({prod_price}){disc_badge}",
                    f"Limited stock alert! Bring home {prod_name} today.{f' Use offer: {discount_text}' if discount_text else ''}",
                ],
                "hashtags": ["#StockMindAI", "#IndianD2C", "#SlowFashionIndia", "#HandcraftedStyle", "#ShopLocal"],
                "email_subject": f"Spotlight: {prod_name}{disc_badge}",
                "email_body": (
                    f"Hi there,\n\nMeet {prod_name} ({prod_price}) — tailored for {target_audience}.\n"
                    f"{f'Special offer: {discount_text}\n' if discount_text else ''}"
                    "\nShop now while stock lasts!"
                ),
                "whatsapp_message": (
                    f"✨ *{prod_name}* is live at {prod_price}! "
                    f"{f'({discount_text}) ' if discount_text else ''}Tap to shop before stock runs out."
                ),
            }

    camp = MarketingCampaign(
        product_id=product.id if product else None,
        campaign_type=campaign_type,
        channel=channel,
        objective=objective,
        target_audience=target_audience,
        language=language,
        tone=tone,
        discount_text=discount_text,
        headline=str(generated.get("headline", prod_name))[:240],
        short_description=str(generated.get("short_description", "")),
        long_description=str(generated.get("long_description", "")),
        cta=str(generated.get("cta", "Shop Now"))[:120],
        captions_json=list(generated.get("captions") or []),
        hashtags_json=list(generated.get("hashtags") or []),
        email_subject=str(generated.get("email_subject", ""))[:240],
        email_body=str(generated.get("email_body", "")),
        whatsapp_message=str(generated.get("whatsapp_message", "")),
        image_url=prod_img,
        status="draft",
    )
    db.add(camp)
    db.commit()
    db.refresh(camp)
    return camp
