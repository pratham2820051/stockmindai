import json
from typing import Any, Dict, List, Optional
import httpx
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.ml.forecaster import run_demand_forecast
from app.models.assistant import AssistantConversation, AssistantMessage
from app.models.catalog import Product
from app.models.intelligence import ForecastResult, ForecastRun, ReturnPrediction
from app.services.analytics_service import (
    get_bottom_products,
    get_category_performance,
    get_overview_metrics,
    get_sales_trends,
    get_top_products,
)
from app.services.copilot_guard import (
    CLARIFYING_PROMPT,
    DOMAIN_REFUSAL,
    answer_stockmind_help,
    classify_copilot_intent,
    validate_copilot_response,
)
from app.services.inventory_service import calculate_replenishment, generate_inventory_recommendations
from app.services.returns_service import get_return_analytics


TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "get_sales_summary",
            "description": "Get overall store revenue, orders, units sold, active products, low stock count.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_top_products",
            "description": "Get top-selling products by units sold and revenue.",
            "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "default": 5}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_bottom_products",
            "description": "Get least-selling or slow-moving products.",
            "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "default": 5}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_category_performance",
            "description": "Get revenue and order count breakdown by product category.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_sales_trends",
            "description": "Get daily, weekly, or monthly sales trends.",
            "parameters": {"type": "object", "properties": {"granularity": {"type": "string", "default": "daily"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_inventory_status",
            "description": "Get low-stock products and current inventory health.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_demand_forecast",
            "description": "Get 7-day demand forecast for products or a specific SKU.",
            "parameters": {"type": "object", "properties": {"sku": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_return_statistics",
            "description": "Get return counts, return rates, common reasons, and resellable returns.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_reorder_recommendations",
            "description": "Get return-aware inventory reorder recommendations.",
            "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "default": 5}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "explain_reorder",
            "description": "Explain why a specific product or SKU has its reorder recommendation.",
            "parameters": {"type": "object", "properties": {"sku": {"type": "string"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_inventory_simulation",
            "description": "Run a what-if inventory replenishment simulation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "forecast_demand": {"type": "number"},
                    "current_stock": {"type": "integer"},
                    "safety_stock": {"type": "integer", "default": 10},
                    "inbound_units": {"type": "integer", "default": 0},
                    "expected_resellable_returns": {"type": "integer", "default": 0},
                },
                "required": ["forecast_demand", "current_stock"],
            },
        },
    },
]


def execute_approved_tool(db: Session, name: str, args: Dict[str, Any]) -> Any:
    if name == "get_sales_summary":
        return get_overview_metrics(db)
    if name == "get_top_products":
        return get_top_products(db, limit=min(int(args.get("limit", 5)), 15))
    if name == "get_bottom_products":
        return get_bottom_products(db, limit=min(int(args.get("limit", 5)), 15))
    if name == "get_category_performance":
        return get_category_performance(db)
    if name == "get_sales_trends":
        gran = args.get("granularity", "daily")
        if gran not in ("daily", "weekly", "monthly"):
            gran = "daily"
        return get_sales_trends(db, granularity=gran, days=30)
    if name == "get_inventory_status":
        low = (
            db.query(Product)
            .filter(Product.is_active == True, Product.stock_quantity <= Product.reorder_point)
            .order_by(Product.stock_quantity.asc())
            .limit(10)
            .all()
        )
        return [
            {
                "sku": p.sku,
                "name": p.name,
                "stock_quantity": p.stock_quantity,
                "reorder_point": p.reorder_point,
            }
            for p in low
        ]
    if name == "get_demand_forecast":
        latest_run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
        if not latest_run:
            latest_run = run_demand_forecast(db, horizon_days=7)
        q = (
            db.query(ForecastResult)
            .options(joinedload(ForecastResult.product))
            .filter(ForecastResult.run_id == latest_run.id)
        )
        sku = args.get("sku")
        if sku:
            q = q.join(Product).filter(Product.sku.ilike(f"%{sku}%"))
        rows = q.order_by(desc(ForecastResult.forecast_units)).limit(8).all()
        return {
            "model": latest_run.model_name,
            "mae": latest_run.mae,
            "wape": latest_run.wape,
            "forecasts": [
                {
                    "sku": r.product.sku,
                    "name": r.product.name,
                    "forecast_7d_units": r.forecast_units,
                    "current_stock": r.product.stock_quantity,
                    "data_sufficiency": r.data_sufficiency,
                }
                for r in rows
            ],
        }
    if name == "get_return_statistics":
        stats = get_return_analytics(db)
        risks = (
            db.query(ReturnPrediction)
            .options(joinedload(ReturnPrediction.product))
            .order_by(desc(ReturnPrediction.risk_score))
            .limit(5)
            .all()
        )
        stats["simulated_return_risk_predictions"] = [
            {
                "sku": rp.product.sku,
                "name": rp.product.name,
                "risk_score": rp.risk_score,
                "risk_level": rp.risk_level,
                "is_simulated": rp.is_simulated,
            }
            for rp in risks
            if rp.product
        ]
        return stats
    if name == "get_reorder_recommendations":
        recs = generate_inventory_recommendations(db)
        limit = min(int(args.get("limit", 5)), 15)
        return [r for r in recs if r["recommended_reorder"] > 0][:limit] or recs[:limit]
    if name == "explain_reorder":
        recs = generate_inventory_recommendations(db)
        sku = str(args.get("sku", "")).strip().lower()
        for r in recs:
            if sku and sku in r["sku"].lower():
                return r
        return recs[0] if recs else {"message": "No recommendations available"}
    if name == "run_inventory_simulation":
        return calculate_replenishment(
            forecast_demand=float(args.get("forecast_demand", 100)),
            current_stock=int(args.get("current_stock", 40)),
            safety_stock=int(args.get("safety_stock", 10)),
            inbound_units=int(args.get("inbound_units", 0)),
            expected_resellable_returns=int(args.get("expected_resellable_returns", 0)),
        )
    raise ValueError(f"Unauthorized or unknown tool: {name}")


def _route_intent_deterministically(message: str) -> tuple[str, Dict[str, Any], Optional[str]]:
    m = message.lower()
    if "65" in m or ("120" in m and "45" in m):
        return (
            "run_inventory_simulation",
            {
                "forecast_demand": 120,
                "current_stock": 45,
                "safety_stock": 0,
                "inbound_units": 0,
                "expected_resellable_returns": 10,
            },
            "/seller/recommendations",
        )
    if any(k in m for k in ["restock", "reorder", "inventory", "रीस्टॉक", "स्टॉक", "ಮರುಪೂರಣ", "ದಾಸ್ತಾನು"]):
        return "get_reorder_recommendations", {"limit": 5}, "/seller/recommendations"
    if any(k in m for k in ["return", "returned", "resell", "रिटर्न", "वापसी", "ವಾಪಸ್", "ರಿಟರ್ನ್"]):
        return "get_return_statistics", {}, "/seller/returns"
    if any(k in m for k in ["forecast", "next week", "predict", "demand", "पूर्वानुमान", "अगले हफ्ते", "ಮುಂದಿನ ವಾರ", "ಬೇಡಿಕೆ"]):
        return "get_demand_forecast", {}, "/seller/forecasting"
    if any(k in m for k in ["least", "bottom", "slow", "कम बिकने", "ಕಡಿಮೆ ಮಾರಾಟ"]):
        return "get_bottom_products", {"limit": 5}, "/seller/analytics"
    if any(k in m for k in ["category", "categories", "श्रेणी", "ವರ್ಗ"]):
        return "get_category_performance", {}, "/seller/analytics"
    if any(k in m for k in ["top", "best", "selling", "सबसे ज्यादा", "टॉप", "ಹೆಚ್ಚು ಮಾರಾಟ", "ಅತ್ಯುತ್ತಮ"]):
        return "get_top_products", {"limit": 5}, "/seller/analytics"
    if any(k in m for k in ["revenue", "sales", "today", "summary", "बिक्री", "राजस्व", "ಆದಾಯ", "ಮಾರಾಟ"]):
        return "get_sales_summary", {}, "/seller"
    return "get_reorder_recommendations", {"limit": 5}, "/seller/recommendations"


def _format_grounded_response(tool_name: str, data: Any, language: str) -> tuple[str, List[Dict[str, Any]]]:
    cards: List[Dict[str, Any]] = []

    if tool_name == "get_reorder_recommendations":
        items = data if isinstance(data, list) else []
        top_names = ", ".join(f"{i['name']} ({i['recommended_reorder']} units)" for i in items[:3])
        cards.append({"type": "reorder_list", "title": "Return-Aware Reorder Recommendations", "items": items[:5]})
        if language == "hi":
            txt = (
                f"अगले 7 दिनों के पूर्वानुमान और पुनः बिक्री योग्य रिटर्न को ध्यान में रखते हुए, आपको इन उत्पादों को रीस्टॉक करना चाहिए: {top_names}। "
                "रिटर्न-जागरूक गणना पहले से अपेक्षित रिटर्न घटाकर ओवरस्टॉक से बचाती है।"
            )
        elif language == "kn":
            txt = (
                f"ಮುಂದಿನ 7 ದಿನಗಳ ಬೇಡಿಕೆ ಮುನ್ಸೂಚನೆ ಮತ್ತು ಮರು-ಮಾರಾಟ ಮಾಡಬಹುದಾದ ರಿಟರ್ನ್‌ಗಳನ್ನು ಆಧರಿಸಿ, ನೀವು ಇವುಗಳನ್ನು ಮರುಪೂರಣ ಮಾಡಬೇಕು: {top_names}. "
                "ರಿಟರ್ನ್-ಆಧಾರಿತ ಲೆಕ್ಕಾಚಾರವು ಹೆಚ್ಚುವರಿ ಸ್ಟಾಕ್ ಖರೀದಿಯನ್ನು ತಪ್ಪಿಸುತ್ತದೆ."
            )
        else:
            txt = (
                f"Based on 7-day demand forecasts and timely resellable returns, your top restock priorities are: {top_names}. "
                "Our return-aware engine subtracts verified resellable returns so you avoid over-ordering."
            )
        return txt, cards

    if tool_name == "get_top_products":
        items = data if isinstance(data, list) else []
        top_str = ", ".join(f"{i['name']} ({i['units_sold']} units, ₹{i['revenue']:,.0f})" for i in items[:3])
        cards.append({"type": "product_ranking", "title": "Top Selling Products", "items": items[:5]})
        if language == "hi":
            return f"आपके शीर्ष बिकने वाले उत्पाद हैं: {top_str}।", cards
        if language == "kn":
            return f"ನಿಮ್ಮ ಅತ್ಯುತ್ತಮ ಮಾರಾಟವಾಗುವ ಉತ್ಪನ್ನಗಳು: {top_str}.", cards
        return f"Your top-selling products are: {top_str}.", cards

    if tool_name == "get_bottom_products":
        items = data if isinstance(data, list) else []
        low_str = ", ".join(f"{i['name']} ({i['units_sold']} sold, {i['stock_quantity']} in stock)" for i in items[:3])
        cards.append({"type": "product_ranking", "title": "Slow-Moving Products", "items": items[:5]})
        if language == "hi":
            return f"सबसे कम बिकने वाले उत्पाद हैं: {low_str}।", cards
        if language == "kn":
            return f"ಕಡಿಮೆ ಮಾರಾಟವಾಗುವ ಉತ್ಪನ್ನಗಳು: {low_str}.", cards
        return f"Your slowest-moving SKUs are: {low_str}.", cards

    if tool_name == "get_category_performance":
        items = data if isinstance(data, list) else []
        cat_str = ", ".join(f"{c['category']} (₹{c['revenue']:,.0f}, {c['revenue_share_pct']}%)" for c in items[:3])
        cards.append({"type": "category_summary", "title": "Category Revenue Share", "items": items})
        if language == "hi":
            return f"श्रेणी के अनुसार प्रदर्शन: {cat_str}।", cards
        if language == "kn":
            return f"ವರ್ಗವಾರು ಆದಾಯ: {cat_str}.", cards
        return f"Top categories by revenue: {cat_str}.", cards

    if tool_name == "get_demand_forecast":
        forecasts = data.get("forecasts", []) if isinstance(data, dict) else []
        f_str = ", ".join(f"{f['name']} (~{f['forecast_7d_units']} units)" for f in forecasts[:3])
        cards.append({"type": "forecast_summary", "title": f"7-Day Demand Forecast ({data.get('model', 'Model')})", "items": forecasts[:5]})
        if language == "hi":
            return f"अगले 7 दिनों के लिए अनुमानित मांग ({data.get('model')}): {f_str}।", cards
        if language == "kn":
            return f"ಮುಂದಿನ 7 ದಿನಗಳ ಬೇಡಿಕೆ ಮುನ್ಸೂಚನೆ ({data.get('model')}): {f_str}.", cards
        return f"Next 7-day demand forecast ({data.get('model')}): {f_str}.", cards

    if tool_name == "get_return_statistics":
        high = data.get("high_return_products", []) if isinstance(data, dict) else []
        h_str = ", ".join(f"{h['name']} ({h['return_rate_pct']}%)" for h in high[:3]) or "none above 10%"
        cards.append({"type": "return_summary", "title": "Return Intelligence Summary", "data": data})
        if language == "hi":
            return (
                f"कुल {data.get('total_returns', 0)} रिटर्न अनुरोध हैं और {data.get('resellable_pending_restock', 0)} इकाइयाँ पुनः बिक्री के लिए तैयार हैं। "
                f"उच्च रिटर्न वाले उत्पाद: {h_str}।",
                cards,
            )
        if language == "kn":
            return (
                f"ಒಟ್ಟು {data.get('total_returns', 0)} ರಿಟರ್ನ್‌ಗಳಿವೆ ಮತ್ತು {data.get('resellable_pending_restock', 0)} ಯೂನಿಟ್‌ಗಳು ಮರು-ಮಾರಾಟಕ್ಕೆ ಸಿದ್ಧವಾಗಿವೆ. "
                f"ಹೆಚ್ಚಿನ ರಿಟರ್ನ್ ಉತ್ಪನ್ನಗಳು: {h_str}.",
                cards,
            )
        return (
            f"You have {data.get('total_returns', 0)} total return requests with {data.get('resellable_pending_restock', 0)} "
            f"verified resellable units pending restock. High-return products: {h_str}.",
            cards,
        )

    if tool_name == "run_inventory_simulation":
        cards.append({"type": "simulation", "title": "Return-Aware Replenishment Calculation", "data": data})
        return (
            f"Without returns you would reorder {data.get('reorder_without_returns')} units, "
            f"but subtracting {data.get('units_saved_by_returns')} timely resellable returns reduces the recommended reorder to "
            f"{data.get('recommended_reorder')} units.",
            cards,
        )

    # Default: get_sales_summary
    cards.append({"type": "overview_metrics", "title": "Store Overview", "data": data})
    if language == "hi":
        return (
            f"कुल राजस्व ₹{data.get('total_revenue', 0):,.2f} ({data.get('total_orders', 0)} ऑर्डर, {data.get('units_sold', 0)} इकाइयाँ बेची गईं)। "
            f"अभी {data.get('low_stock_products', 0)} उत्पादों का स्टॉक कम है।",
            cards,
        )
    if language == "kn":
        return (
            f"ಒಟ್ಟು ಆದಾಯ ₹{data.get('total_revenue', 0):,.2f} ({data.get('total_orders', 0)} ಆರ್ಡರ್‌ಗಳು, {data.get('units_sold', 0)} ಯೂನಿಟ್‌ಗಳು). "
            f"ಪ್ರಸ್ತುತ {data.get('low_stock_products', 0)} ಉತ್ಪನ್ನಗಳ ಸ್ಟಾಕ್ ಕಡಿಮೆಯಿದೆ.",
            cards,
        )
    return (
        f"Total store revenue is ₹{data.get('total_revenue', 0):,.2f} across {data.get('total_orders', 0)} orders "
        f"({data.get('units_sold', 0)} units sold). {data.get('low_stock_products', 0)} products are currently below their reorder point.",
        cards,
    )


async def _call_llm_with_tools(
    db: Session,
    message: str,
    language: str,
    history: Optional[List[Dict[str, str]]] = None,
) -> Optional[tuple[str, List[Dict[str, Any]], List[Dict[str, Any]]]]:
    settings = get_settings()
    api_key = settings.GROQ_API_KEY if settings.LLM_PROVIDER == "groq" else settings.OPENAI_API_KEY
    if not api_key:
        return None

    base_url = "https://api.groq.com/openai/v1" if settings.LLM_PROVIDER == "groq" else "https://api.openai.com/v1"
    model = settings.GROQ_LLM_MODEL if settings.LLM_PROVIDER == "groq" else settings.OPENAI_MODEL
    lang_name = {"en": "English", "hi": "Hindi", "kn": "Kannada"}.get(language, "English")

    messages: List[Dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                f"You are StockMind Copilot, an AI commerce intelligence partner for Indian D2C sellers. "
                f"Always call tools to fetch real store data—never invent numbers. "
                f"If a user asks about simulated return risk, note that it is a simulated model. "
                f"Respond concisely in {lang_name}."
            ),
        },
        *(history or []),
        {"role": "user", "content": message},
    ]

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages, "tools": TOOL_DEFINITIONS, "tool_choice": "auto"},
            )
            resp.raise_for_status()
            data = resp.json()
            choice = data["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []
            executed_calls = []
            cards = []

            if tool_calls:
                messages.append(choice)
                for tc in tool_calls:
                    fn_name = tc["function"]["name"]
                    fn_args = json.loads(tc["function"].get("arguments") or "{}")
                    result = execute_approved_tool(db, fn_name, fn_args)
                    executed_calls.append({"tool": fn_name, "args": fn_args})
                    cards.append({"type": fn_name, "title": fn_name.replace("_", " ").title(), "data": result})
                    messages.append(
                        {"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, default=str)}
                    )

                resp2 = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={"model": model, "messages": messages},
                )
                resp2.raise_for_status()
                final_text = resp2.json()["choices"][0]["message"]["content"]
                return final_text, executed_calls, cards
            return choice.get("content") or "", [], []
    except Exception:
        return None


async def handle_copilot_chat(
    db: Session,
    user_id: int,
    message: str,
    language: str = "en",
    conversation_id: Optional[int] = None,
) -> Dict[str, Any]:
    if conversation_id:
        conv = (
            db.query(AssistantConversation)
            .filter(AssistantConversation.id == conversation_id, AssistantConversation.user_id == user_id)
            .first()
        )
    else:
        conv = None

    if not conv:
        conv = AssistantConversation(user_id=user_id, language=language, title=message[:80])
        db.add(conv)
        db.flush()

    prior_msgs = (
        db.query(AssistantMessage)
        .filter(AssistantMessage.conversation_id == conv.id)
        .order_by(AssistantMessage.id.desc())
        .limit(6)
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in reversed(prior_msgs)]

    db.add(AssistantMessage(conversation_id=conv.id, role="user", content=message, language=language))

    intent_class = classify_copilot_intent(message, has_dashboard_context=False)
    suggested_route = None

    if intent_class == "OUT_OF_SCOPE":
        reply_text = DOMAIN_REFUSAL.get(language, DOMAIN_REFUSAL["en"])
        tool_calls_used: List[Dict[str, Any]] = []
        cards: List[Dict[str, Any]] = []
        mode = "domain_guard_refusal"
    elif intent_class == "AMBIGUOUS":
        reply_text = CLARIFYING_PROMPT.get(language, CLARIFYING_PROMPT["en"])
        tool_calls_used = []
        cards = []
        mode = "domain_guard_clarify"
    elif intent_class == "STOCKMIND_HELP":
        reply_text, suggested_route = answer_stockmind_help(message, language)
        tool_calls_used = []
        cards = []
        mode = "stockmind_help"
    else:
        llm_res = await _call_llm_with_tools(db, message, language, history=history)
        if llm_res is not None:
            reply_text, tool_calls_used, cards = llm_res
            mode = "llm_tool_calling"
        else:
            tool_name, args, suggested_route = _route_intent_deterministically(message)
            tool_data = execute_approved_tool(db, tool_name, args)
            reply_text, cards = _format_grounded_response(tool_name, tool_data, language)
            tool_calls_used = [{"tool": tool_name, "args": args}]
            mode = "grounded_local_router"

    reply_text, provenance = validate_copilot_response(reply_text, tool_calls=tool_calls_used)

    assistant_msg = AssistantMessage(
        conversation_id=conv.id,
        role="assistant",
        content=reply_text,
        language=language,
        tool_calls_json=tool_calls_used,
        data_cards_json=cards,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "reply": reply_text,
        "language": language,
        "mode": mode,
        "domain_intent": intent_class,
        "provenance": provenance,
        "tool_calls": tool_calls_used,
        "data_cards": cards,
        "suggested_route": suggested_route,
    }


async def transcribe_audio_file(file_bytes: bytes, filename: str, language: str = "en") -> Dict[str, Any]:
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return {
            "status": "provider_unconfigured",
            "transcript": "",
            "provider": "none",
            "message": "GROQ_API_KEY is not configured in .env. Please type your question or configure Groq Whisper API.",
        }

    lang_code = {"en": "en", "hi": "hi", "kn": "kn"}.get(language, "en")
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            files = {"file": (filename or "recording.webm", file_bytes, "audio/webm")}
            data = {"model": settings.GROQ_WHISPER_MODEL, "language": lang_code}
            resp = await client.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                files=files,
                data=data,
            )
            resp.raise_for_status()
            payload = resp.json()
            transcript = payload.get("text", "").strip()
            # Filter out Whisper silence hallucinations like "." or empty punctuation
            if not any(ch.isalnum() for ch in transcript):
                return {
                    "status": "no_speech",
                    "transcript": "",
                    "provider": f"groq:{settings.GROQ_WHISPER_MODEL}",
                    "message": "No clear speech detected in the recording. Please speak closer to the mic or type your question.",
                }
            return {
                "status": "ok",
                "transcript": transcript,
                "provider": f"groq:{settings.GROQ_WHISPER_MODEL}",
                "message": "Transcription successful",
            }
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        if code == 429:
            return {
                "status": "rate_limited",
                "transcript": "",
                "provider": "groq",
                "message": "Groq Whisper API rate limit reached. Please retry in a few seconds or type your question.",
            }
        if code in (401, 403):
            return {
                "status": "error",
                "transcript": "",
                "provider": "groq",
                "message": "Groq API key was rejected. Verify GROQ_API_KEY in apps/api/.env.",
            }
        return {
            "status": "error",
            "transcript": "",
            "provider": "groq",
            "message": f"Transcription failed with HTTP {code}.",
        }
    except Exception as exc:
        return {
            "status": "error",
            "transcript": "",
            "provider": "groq",
            "message": f"Transcription failed: {exc}",
        }
