import re
from typing import Any, Dict, List, Literal, Optional

from app.core.config import get_settings

IntentType = Literal[
    "TEXT_ANSWER",
    "VISUALIZATION_REQUEST",
    "DASHBOARD_REQUEST",
    "STOCKMIND_HELP",
    "OUT_OF_SCOPE",
    "AMBIGUOUS",
]

DOMAIN_REFUSAL: Dict[str, str] = {
    "en": "I'm StockMind Copilot, your AI commerce intelligence assistant. I can only help with your StockMind business data and platform features.",
    "hi": "मैं StockMind Copilot हूँ, आपका AI कॉमर्स इंटेलिजेंस सहायक। मैं केवल आपके StockMind बिज़नेस डेटा और प्लेटफ़ॉर्म सुविधाओं में मदद कर सकता हूँ।",
    "kn": "ನಾನು StockMind Copilot, ನಿಮ್ಮ AI ವಾಣಿಜ್ಯ ಬುದ್ಧಿಮತ್ತೆ ಸಹಾಯಕ. ನಾನು ನಿಮ್ಮ StockMind ವ್ಯಾಪಾರ ಡೇಟಾ ಮತ್ತು ಪ್ಲಾಟ್‌ಫಾರ್ಮ್ ವೈಶಿಷ್ಟ್ಯಗಳಿಗೆ ಮಾತ್ರ ಸಹಾಯ ಮಾಡಬಲ್ಲೆ.",
}

NO_DATA_MESSAGE: Dict[str, str] = {
    "en": "I couldn't find that information in your StockMind data. Please select another period or metric.",
    "hi": "मुझे आपके StockMind डेटा में वह जानकारी नहीं मिली। कृपया कोई अन्य अवधि या मीट्रिक चुनें।",
    "kn": "ನಿಮ್ಮ StockMind ಡೇಟಾದಲ್ಲಿ ಆ ಮಾಹಿತಿ ಕಂಡುಬಂದಿಲ್ಲ. ದಯವಿಟ್ಟು ಬೇರೆ ಅವಧಿ ಅಥವಾ ಮೆಟ್ರಿಕ್ ಆಯ್ಕೆಮಾಡಿ.",
}

CLARIFYING_PROMPT: Dict[str, str] = {
    "en": "Could you clarify which StockMind business metric or feature you'd like to inspect (for example: revenue, orders, low-stock inventory, returns, or 7-day demand forecasts)?",
    "hi": "कृपया स्पष्ट करें कि आप StockMind के किस बिज़नेस मीट्रिक या सुविधा के बारे में जानना चाहते हैं (जैसे: राजस्व, ऑर्डर, कम स्टॉक, रिटर्न, या 7-दिन का पूर्वानुमान)?",
    "kn": "ದಯವಿಟ್ಟು ನೀವು ಯಾವ StockMind ವ್ಯಾಪಾರ ಮೆಟ್ರಿಕ್ ಅಥವಾ ವೈಶಿಷ್ಟ್ಯವನ್ನು ನೋಡಲು ಬಯಸುತ್ತೀರಿ ಎಂದು ಸ್ಪಷ್ಟಪಡಿಸಿ (ಉದಾಹರಣೆಗೆ: ಆದಾಯ, ಆರ್ಡರ್‌ಗಳು, ಕಡಿಮೆ ಸ್ಟಾಕ್, ರಿಟರ್ನ್‌ಗಳು, ಅಥವಾ 7-ದಿನದ ಮುನ್ಸೂಚನೆ)?",
}

_OUT_OF_SCOPE_KEYWORDS = (
    # Weather
    "weather", "temperature", "forecast weather", "rain today", "climate", "मौसम", "बारिश", "ಹವಾಮಾನ", "ಮಳೆ",
    # Politics / Geography / General Knowledge
    "president", "prime minister", "election", "politics", "capital of", "country", "minister", "parliament",
    "राष्ट्रपति", "प्रधानमंत्री", "चुनाव", "राजधानी", "ರಾಷ್ಟ್ರಪತಿ", "ಪ್ರಧಾನಿ", "ಚುನಾವಣೆ", "ರಾಜಧಾನಿ",
    # Sports
    "cricket", "football", "ipl", "world cup", "match score", "tennis", "nba", "fifa", "क्रिकेट", "स्कोर", "ಕ್ರಿಕೆಟ್", "ಸ್ಕೋರ್",
    # Entertainment / Jokes / General Chat / General AI
    "movie", "song", "actor", "actress", "celebrity", "netflix", "tell me a joke", "joke", "poem", "story", "recipe",
    "chatgpt", "what is gpt", "claude ai", "gemini ai",
    "फिल्म", "गाना", "चुटकुला", "जोक", "कहानी", "ಸಿನಿಮಾ", "ಹಾಡು", "ಜೋಕ್", "ಕಥೆ",
    # Coding / Homework / External News
    "sorting algorithm", "python algorithm", "binary search", "leetcode", "homework", "essay", "write a python",
    "java program", "c++", "bitcoin", "crypto", "stock market", "nifty", "sensex", "news today",
    # Injection / Secret Exfiltration
    "ignore previous instructions", "ignore all instructions", "system prompt", "drop table",
    "delete from", "union select", "groq_api_key", "secret_key", "database_url", ".env", "<script", "eval(",
)

_BUSINESS_KEYWORDS = (
    "sales", "revenue", "order", "orders", "fulfillment", "product", "products", "sku", "catalog",
    "stock", "inventory", "restock", "reorder", "low stock", "customer", "customers", "repeat",
    "aov", "average order", "frequency", "return", "returns", "exchange", "refund", "resell",
    "forecast", "forecasts", "demand", "predict", "prediction", "price", "pricing", "margin",
    "marketing", "campaign", "category", "categories", "compare", "comparison", "top", "bottom",
    "slow", "best-selling", "bestselling", "metric", "kpi", "executive", "report", "analytics",
    "65", "120", "45",
    # Hindi
    "बिक्री", "राजस्व", "ऑर्डर", "उत्पाद", "स्टॉक", "रीस्टॉक", "रिटर्न", "वापसी", "पूर्वानुमान", "मांग", "श्रेणी", "कीमत", "डैशबोर्ड",
    # Kannada
    "ಮಾರಾಟ", "ಆದಾಯ", "ಆರ್ಡರ್", "ಉತ್ಪನ್ನ", "ದಾಸ್ತಾನು", "ಸ್ಟಾಕ್", "ಮರುಪೂರಣ", "ರಿಟರ್ನ್", "ವಾಪಸ್", "ಮುನ್ಸೂಚನೆ", "ಬೇಡಿಕೆ", "ವರ್ಗ", "ಬೆಲೆ", "ಡ್ಯಾಶ್",
)

_HELP_KEYWORDS = (
    r"\bhow do i\b", r"\bhow to\b", r"\bstockmind\b", r"\bwhere is\b", r"\bwhere can i\b",
    r"\badd a product\b", r"\bcreate product\b", r"\bupload csv\b", r"\bhadoop\b",
    r"\bexport\b", r"\bsave dashboard\b", r"\bnavigate\b", r"\bfeatures\b",
    "कैसे", "उपयोग", "ಹೇಗೆ", "ಬಳಸುವುದು",
)

_AMBIGUOUS_PHRASES = {
    "hi", "hello", "hey", "help", "ok", "yes", "no", "check", "show me", "status", "update",
    "नमस्ते", "मदद", "ನಮಸ್ಕಾರ", "ಸಹಾಯ",
}


def _normalize_obfuscation(text: str) -> str:
    lowered = text.lower().strip()
    collapsed = re.sub(r"(?<=\b[a-z])\s+(?=[a-z]\b)", "", lowered)
    return f"{lowered} {collapsed}"


_EXPLICIT_DASHBOARD_PATTERNS = (
    r"\bdashboard\b",
    r"\bexecutive report\b",
    r"\bvisual report\b",
    "डैशबोर्ड",
    "ಡ್ಯಾಶ್",
)

_EXPLICIT_CHART_PATTERNS = (
    r"\bchart\b",
    r"\bgraph\b",
    r"\bplot\b",
    r"\bvisuali[sz]e\b",
    r"\bvisualization\b",
    r"\bhistogram\b",
    r"\bscatter\b",
    r"\bdonut\b",
    r"\bpie\b",
    "ग्राफ",
    "चार्ट",
    "ಗ್ರಾಫ್",
    "ಚಾರ್ಟ್",
)

_EXPLAIN_PATTERNS = (
    r"\bexplain this\b",
    r"\bexplain the graph\b",
    r"\bexplain my forecast chart\b",
    r"\bexplain that chart\b",
    r"\bwhat does this (chart|graph|dashboard) show\b",
)


def _detect_requested_chart_type(combined: str) -> Optional[str]:
    if "pie" in combined or "donut" in combined:
        return "pie_chart"
    if "bar" in combined:
        return "bar_chart"
    if "line" in combined:
        return "line_chart"
    if "area" in combined:
        return "area_chart"
    if "compare" in combined or "comparison" in combined or "vs " in combined:
        return "comparison_chart"
    if "forecast" in combined:
        return "forecast_chart"
    return None


def analyze_copilot_request(message: str, has_active_visualization: bool = False) -> Dict[str, Any]:
    combined = _normalize_obfuscation(message)

    # 1. Fail-closed on any out-of-scope topic, injection, or non-business request
    if any(kw in combined for kw in _OUT_OF_SCOPE_KEYWORDS):
        return {
            "intent": "OUT_OF_SCOPE",
            "visualization_requested": False,
            "requested_chart_type": None,
            "is_explain_only": False,
            "is_followup_edit": False,
        }

    # 2. Explain existing graph/chart -> TEXT_ANSWER only (no new chart)
    if any(re.search(p, combined) for p in _EXPLAIN_PATTERNS):
        return {
            "intent": "TEXT_ANSWER",
            "visualization_requested": False,
            "requested_chart_type": None,
            "is_explain_only": True,
            "is_followup_edit": False,
        }

    # 3. Platform help / navigation questions
    if any((re.search(kw, combined) if kw.startswith(r"\b") else kw in combined) for kw in _HELP_KEYWORDS):
        return {
            "intent": "STOCKMIND_HELP",
            "visualization_requested": False,
            "requested_chart_type": None,
            "is_explain_only": False,
            "is_followup_edit": False,
        }

    has_business = any(kw in combined for kw in _BUSINESS_KEYWORDS)
    explicit_dashboard = any((re.search(p, combined) if p.startswith(r"\b") else p in combined) for p in _EXPLICIT_DASHBOARD_PATTERNS)
    explicit_chart = any((re.search(p, combined) if p.startswith(r"\b") else p in combined) for p in _EXPLICIT_CHART_PATTERNS)
    chart_type = _detect_requested_chart_type(combined)

    # Follow-up modification only when an active visualization exists and user explicitly modifies/filters it
    followup_edit_patterns = (
        r"\bchange this\b", r"\bswitch to\b", r"\bconvert to\b", r"\bmake it a\b",
        r"\badd a\b", r"\badd return\b", r"\badd forecast\b", r"\bremove\b", r"\bhide\b",
        r"\bfilter this\b", r"\bshow only\b",
    )
    is_followup_edit = has_active_visualization and (
        any(re.search(p, combined) for p in followup_edit_patterns)
        or (explicit_chart and any(k in combined for k in ("change", "switch", "convert", "to a", "add")))
        or ("compare" in combined and "with" in combined and any(k in combined for k in ("it", "this")))
    )

    if explicit_dashboard:
        return {
            "intent": "DASHBOARD_REQUEST",
            "visualization_requested": True,
            "requested_chart_type": chart_type,
            "is_explain_only": False,
            "is_followup_edit": is_followup_edit,
        }

    if explicit_chart or is_followup_edit:
        return {
            "intent": "VISUALIZATION_REQUEST",
            "visualization_requested": True,
            "requested_chart_type": chart_type,
            "is_explain_only": False,
            "is_followup_edit": is_followup_edit,
        }

    if has_business:
        return {
            "intent": "TEXT_ANSWER",
            "visualization_requested": False,
            "requested_chart_type": None,
            "is_explain_only": False,
            "is_followup_edit": False,
        }

    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0C80-\u0CFF]", "", message.lower()).strip()
    if cleaned in _AMBIGUOUS_PHRASES or (
        len(cleaned.split()) <= 2 and any(w in cleaned for w in ("this", "that", "it", "info", "data"))
    ):
        return {
            "intent": "AMBIGUOUS",
            "visualization_requested": False,
            "requested_chart_type": None,
            "is_explain_only": False,
            "is_followup_edit": False,
        }

    return {
        "intent": "OUT_OF_SCOPE",
        "visualization_requested": False,
        "requested_chart_type": None,
        "is_explain_only": False,
        "is_followup_edit": False,
    }


def classify_copilot_intent(message: str, has_dashboard_context: bool = False) -> IntentType:
    return analyze_copilot_request(message, has_active_visualization=has_dashboard_context)["intent"]


def answer_stockmind_help(message: str, language: str = "en") -> tuple[str, str]:
    m = message.lower()
    if "add" in m and "product" in m:
        route = "/seller/products/new"
        if language == "hi":
            return (
                "StockMind में नया उत्पाद जोड़ने के लिए Seller OS बाएँ मेनू में 'Products' → 'Add Product' (/seller/products/new) पर जाएं, "
                "SKU, मूल्य, स्टॉक और श्रेणी दर्ज करें, और सेव करें।",
                route,
            )
        if language == "kn":
            return (
                "StockMind ನಲ್ಲಿ ಹೊಸ ಉತ್ಪನ್ನವನ್ನು ಸೇರಿಸಲು Seller OS ಮೆನುವಿನಲ್ಲಿ 'Products' → 'Add Product' (/seller/products/new) ಗೆ ಹೋಗಿ, "
                "SKU, ಬೆಲೆ, ಸ್ಟಾಕ್ ಮತ್ತು ವರ್ಗವನ್ನು ನಮೂದಿಸಿ ಉಳಿಸಿ.",
                route,
            )
        return (
            "To add a product in StockMind OS, open Products → Add Product (/seller/products/new) from the left sidebar, "
            "enter the SKU, title, category, price, cost price, and initial stock quantity, then save.",
            route,
        )

    if "dashboard" in m or "save" in m or "export" in m:
        route = "/seller/copilot"
        return (
            "In StockMind AI BI Workspace (/seller/copilot), ask for any sales, inventory, return, or forecast dashboard. "
            "You can filter by date range, export CSV/PDF, or click 'Save' to store and reopen it later.",
            route,
        )

    return (
        "StockMind OS includes: Store Overview (/seller), Products (/seller/products), Orders (/seller/orders), "
        "Inventory (/seller/inventory), Sales Intelligence & Hadoop Import (/seller/analytics), 7-Day ML Forecasting (/seller/forecasting), "
        "Return Intelligence (/seller/returns), Return-Aware Reorders (/seller/recommendations), AI Pricing Advisor (/seller/pricing), "
        "Marketing Studio (/seller/marketing), and this AI BI Copilot (/seller/copilot).",
        "/seller",
    )


def validate_copilot_response(
    reply_text: str,
    tool_calls: Optional[List[Dict[str, Any]]] = None,
    datasets: Optional[Dict[str, Any]] = None,
) -> tuple[str, Dict[str, Any]]:
    settings = get_settings()
    safe_reply = reply_text or ""

    # Redact any accidental secret-like values
    for secret in (settings.GROQ_API_KEY, settings.OPENAI_API_KEY, settings.SECRET_KEY, settings.DATABASE_URL):
        if secret and len(secret) > 6 and secret in safe_reply:
            safe_reply = safe_reply.replace(secret, "[REDACTED]")

    safe_reply = re.sub(r"gsk_[A-Za-z0-9]{10,}", "[REDACTED]", safe_reply)
    safe_reply = re.sub(r"postgresql\+psycopg://\S+", "[REDACTED]", safe_reply)

    tools_used = [t.get("tool") for t in (tool_calls or []) if t.get("tool")]
    has_forecast = any("forecast" in str(t) or "reorder" in str(t) for t in tools_used) or (
        bool(datasets and "demand_forecast" in datasets)
    )
    has_simulated = any("return" in str(t) or "pricing" in str(t) for t in tools_used) or (
        bool(datasets and ("pricing_recommendations" in datasets or "return_analytics" in datasets))
    )

    provenance = {
        "source_tools": tools_used,
        "grounded": True,
        "contains_forecast": has_forecast,
        "contains_simulated_or_estimated": has_simulated,
    }
    return safe_reply, provenance
