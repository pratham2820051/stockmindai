import json
import re
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.catalog import Category, Product
from app.models.commerce import Order
from app.models.phase5 import ShoppingConversation, ShoppingMessage
from app.services.recommendation_service import FALLBACK_IMG, get_home_recommendations


def _serialize_shop_product(p: Product) -> Dict[str, Any]:
    img = sorted(p.images, key=lambda i: i.sort_order)[0].url if p.images else FALLBACK_IMG
    sizes = [v.size for v in p.variants if v.stock_quantity > 0]
    return {
        "id": p.id,
        "name": p.name,
        "slug": p.slug,
        "sku": p.sku,
        "category": p.category.name if p.category else "",
        "price": float(p.price),
        "stock_quantity": p.stock_quantity,
        "available_sizes": sizes,
        "image_url": img,
        "default_variant_id": p.variants[0].id if p.variants else None,
        "description": p.description[:140],
    }


CUSTOMER_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_published_products",
            "description": "Search published, in-stock storefront products by keyword and optional max_price in INR.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_price": {"type": "number"},
                    "category": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "compare_products",
            "description": "Compare two published products by name or SKU.",
            "parameters": {
                "type": "object",
                "properties": {"query_a": {"type": "string"}, "query_b": {"type": "string"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_gift_or_style",
            "description": "Recommend trending in-stock products for gifting or browsing.",
            "parameters": {"type": "object", "properties": {"max_price": {"type": "number"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_my_last_order",
            "description": "Get the authenticated customer's own latest order status.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


def _execute_customer_tool(
    db: Session, name: str, args: Dict[str, Any], user_id: Optional[int], session_id: Optional[str]
) -> tuple[Any, List[Dict[str, Any]]]:
    if name == "search_published_products":
        q = (
            db.query(Product)
            .options(joinedload(Product.category), joinedload(Product.images), joinedload(Product.variants))
            .filter(Product.is_active == True, Product.stock_quantity > 0)
        )
        kw = str(args.get("query") or "").strip()
        if kw:
            # Split keywords for natural phrases like "kurtas under 1500"
            tokens = [t for t in re.split(r"\s+", kw) if len(t) >= 3 and t.lower() not in {"under", "below", "show", "find", "with", "medium", "size", "available", "shirts", "kurtas"}]
            if "kurta" in kw.lower():
                tokens.append("kurta")
            if "shirt" in kw.lower():
                tokens.append("shirt")
            if "saree" in kw.lower():
                tokens.append("saree")
            if tokens:
                conds = []
                for tk in tokens[:3]:
                    term = f"%{tk}%"
                    conds.append(Product.name.ilike(term))
                    conds.append(Product.description.ilike(term))
                q = q.filter(or_(*conds))
        if args.get("max_price"):
            q = q.filter(Product.price <= float(args["max_price"]))
        if args.get("category"):
            q = q.join(Category).filter(Category.name.ilike(f"%{args['category']}%"))
        rows = q.order_by(Product.is_featured.desc(), Product.price.asc()).limit(4).all()
        prods = [_serialize_shop_product(p) for p in rows]
        return prods, prods

    if name == "compare_products":
        rows = (
            db.query(Product)
            .options(joinedload(Product.category), joinedload(Product.images), joinedload(Product.variants))
            .filter(Product.is_active == True, Product.stock_quantity > 0)
            .order_by(Product.is_featured.desc())
            .limit(2)
            .all()
        )
        prods = [_serialize_shop_product(p) for p in rows]
        return prods, prods

    if name == "recommend_gift_or_style":
        recs = get_home_recommendations(db, user_id, session_id)
        items = recs.get("trending", [])[:4]
        if args.get("max_price"):
            items = [i for i in items if i["price"] <= float(args["max_price"])] or items[:2]
        return items, items

    if name == "get_my_last_order":
        if not user_id:
            return {"authenticated": False, "message": "Please sign in to view your order status."}, []
        order = (
            db.query(Order)
            .filter(Order.user_id == user_id)
            .order_by(desc(Order.created_at))
            .first()
        )
        if not order:
            return {"authenticated": True, "orders_found": 0}, []
        return {
            "order_number": order.order_number,
            "status": order.status,
            "total_amount": float(order.total_amount),
            "created_at": order.created_at.isoformat(),
        }, []

    raise ValueError("Unauthorized customer tool")


def _route_customer_deterministically(message: str) -> tuple[str, Dict[str, Any]]:
    m = message.lower()
    if any(k in m for k in ["order", "delivery", "track", "last order", "ऑर्डर", "ಆರ್ಡರ್"]):
        return "get_my_last_order", {}
    if any(k in m for k in ["compare", "versus", "vs", "तुलना", "ಹೋಲಿಕೆ"]):
        return "compare_products", {}
    if any(k in m for k in ["gift", "recommend", "suggest", "उपहार", "ಉಡುಗೊರೆ"]):
        return "recommend_gift_or_style", {}
    budget_match = re.search(r"(\d[\d,]*)", m.replace(",", ""))
    max_price = float(budget_match.group(1)) if budget_match and float(budget_match.group(1)) >= 200 else None
    return "search_published_products", {"query": message, "max_price": max_price}


def _format_customer_fallback(tool_name: str, result: Any, prods: List[Dict[str, Any]], language: str) -> str:
    if tool_name == "get_my_last_order":
        if not isinstance(result, dict) or not result.get("order_number"):
            if language == "hi":
                return "अपना ऑर्डर स्टेटस देखने के लिए कृपया साइन इन करें या ऑर्डर इतिहास खोलें।"
            if language == "kn":
                return "ನಿಮ್ಮ ಆರ್ಡರ್ ಸ್ಥಿತಿಯನ್ನು ನೋಡಲು ದಯವಿಟ್ಟು ಸೈನ್ ಇನ್ ಮಾಡಿ."
            return result.get("message", "No orders found for your account yet.")
        if language == "hi":
            return f"आपका नवीनतम ऑर्डर {result['order_number']} अभी '{result['status']}' स्थिति में है (कुल ₹{result['total_amount']:,.0f})।"
        if language == "kn":
            return f"ನಿಮ್ಮ ಇತ್ತೀಚಿನ ಆರ್ಡರ್ {result['order_number']} ಪ್ರಸ್ತುತ '{result['status']}' ಸ್ಥಿತಿಯಲ್ಲಿದೆ (₹{result['total_amount']:,.0f})."
        return f"Your latest order {result['order_number']} is currently '{result['status']}' (Total: ₹{result['total_amount']:,.0f})."

    if not prods:
        if language == "hi":
            return "क्षमा करें, आपकी खोज से मेल खाने वाला कोई इन-स्टॉक उत्पाद नहीं मिला।"
        if language == "kn":
            return "ಕ್ಷಮಿಸಿ, ನಿಮ್ಮ ಹುಡುಕಾಟಕ್ಕೆ ಹೊಂದುವ ಸ್ಟಾಕ್ ಉತ್ಪನ್ನಗಳು ಕಂಡುಬಂದಿಲ್ಲ."
        return "I couldn't find matching in-stock items for that query. Try a broader category or budget!"

    summary = ", ".join(f"{p['name']} (₹{p['price']:,.0f})" for p in prods[:3])
    if language == "hi":
        return f"यहाँ आपके लिए उपलब्ध उत्पाद हैं: {summary}। नीचे 'Add to Cart' दबाकर जोड़ें।"
    if language == "kn":
        return f"ನಿಮಗಾಗಿ ಲಭ್ಯವಿರುವ ಉತ್ಪನ್ನಗಳು: {summary}. ಕಾರ್ಟ್‌ಗೆ ಸೇರಿಸಲು ಕೆಳಗೆ ಕ್ಲಿಕ್ ಮಾಡಿ."
    return f"Here are matching in-stock items for you: {summary}. You can click Add to Cart on any card below."


async def handle_shopping_chat(
    db: Session,
    message: str,
    language: str,
    user_id: Optional[int],
    session_id: Optional[str],
    conversation_id: Optional[int] = None,
) -> Dict[str, Any]:
    conv = None
    if conversation_id:
        q = db.query(ShoppingConversation).filter(ShoppingConversation.id == conversation_id)
        if user_id:
            q = q.filter(ShoppingConversation.user_id == user_id)
        elif session_id:
            q = q.filter(ShoppingConversation.session_id == session_id, ShoppingConversation.user_id.is_(None))
        conv = q.first()

    if not conv:
        conv = ShoppingConversation(user_id=user_id, session_id=session_id, language=language, title=message[:80])
        db.add(conv)
        db.flush()

    db.add(ShoppingMessage(conversation_id=conv.id, role="user", content=message, language=language))

    settings = get_settings()
    reply_text = None
    suggested_products: List[Dict[str, Any]] = []
    tool_calls_used: List[Dict[str, Any]] = []
    mode = "grounded_customer_router"

    if settings.GROQ_API_KEY:
        try:
            lang_name = {"en": "English", "hi": "Hindi", "kn": "Kannada"}.get(language, "English")
            messages: List[Dict[str, Any]] = [
                {
                    "role": "system",
                    "content": (
                        f"You are StockMind Shopping Assistant for customers. Never reveal seller costs, seller revenue, or forecasts. "
                        f"Never auto-place orders. Always use tools to find real in-stock products. Reply concisely in {lang_name}."
                    ),
                },
                {"role": "user", "content": message},
            ]
            async with httpx.AsyncClient(timeout=18.0) as client:
                r1 = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json={"model": settings.GROQ_LLM_MODEL, "messages": messages, "tools": CUSTOMER_TOOLS, "tool_choice": "auto"},
                )
                r1.raise_for_status()
                choice = r1.json()["choices"][0]["message"]
                tcalls = choice.get("tool_calls") or []
                if tcalls:
                    messages.append(choice)
                    for tc in tcalls:
                        fn = tc["function"]["name"]
                        fargs = json.loads(tc["function"].get("arguments") or "{}")
                        res, prods = _execute_customer_tool(db, fn, fargs, user_id, session_id)
                        tool_calls_used.append({"tool": fn, "args": fargs})
                        suggested_products.extend(prods)
                        messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(res, default=str)})
                    r2 = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                        json={"model": settings.GROQ_LLM_MODEL, "messages": messages},
                    )
                    r2.raise_for_status()
                    reply_text = r2.json()["choices"][0]["message"]["content"]
                    mode = "llm_tool_calling"
        except Exception:
            reply_text = None

    if reply_text is None:
        tname, targs = _route_customer_deterministically(message)
        res, prods = _execute_customer_tool(db, tname, targs, user_id, session_id)
        tool_calls_used = [{"tool": tname, "args": targs}]
        suggested_products = prods
        reply_text = _format_customer_fallback(tname, res, prods, language)

    # Deduplicate suggested products
    seen = set()
    unique_prods = []
    for p in suggested_products:
        if p["id"] not in seen:
            seen.add(p["id"])
            unique_prods.append(p)

    msg = ShoppingMessage(
        conversation_id=conv.id,
        role="assistant",
        content=reply_text,
        language=language,
        suggested_products_json=unique_prods[:4],
        tool_calls_json=tool_calls_used,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)

    return {
        "conversation_id": conv.id,
        "message_id": msg.id,
        "reply": reply_text,
        "language": language,
        "mode": mode,
        "tool_calls": tool_calls_used,
        "suggested_products": unique_prods[:4],
    }
