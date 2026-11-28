import re
from typing import Any, Dict, List, Literal, Optional

from app.core.config import get_settings

IntentType = Literal[
    "BUSINESS_DATA",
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
    # Entertainment / Jokes / General Chat
    "movie", "song", "actor", "actress", "celebrity", "netflix", "tell me a joke", "joke", "poem", "story", "recipe",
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

_DASHBOARD_KEYWORDS = (
    "dashboard", "chart", "graph", "line chart", "bar chart", "area chart", "pie chart",
    "table", "kpi", "visual", "plot", "report", "डैशबोर्ड", "चार्ट", "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", "ಚಾರ್ಟ್",
)

_FOLLOWUP_MODIFIER_KEYWORDS = (
    "change this", "switch to", "convert to", "filter", "top 5", "top 10", "only ",
    "last 7", "last 14", "last 30", "last 60", "last 90", "previous month", "last month",
    "last week", "remove ", "hide ", "add ", "beside ", "explain this", "explain my",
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
    # Collapse single-letter spacing obfuscation like "w e a t h e r" -> "weather"
    collapsed = re.sub(r"(?<=\b[a-z])\s+(?=[a-z]\b)", "", lowered)
    return f"{lowered} {collapsed}"


def classify_copilot_intent(message: str, has_dashboard_context: bool = False) -> IntentType:
    combined = _normalize_obfuscation(message)

    # 1. Fail-closed on any out-of-scope topic, injection, or non-business request
    if any(kw in combined for kw in _OUT_OF_SCOPE_KEYWORDS):
        return "OUT_OF_SCOPE"

    # 2. Platform help / navigation questions (word-boundary safe)
    if any((re.search(kw, combined) if kw.startswith(r"\b") else kw in combined) for kw in _HELP_KEYWORDS):
        return "STOCKMIND_HELP"

    has_business = any(kw in combined for kw in _BUSINESS_KEYWORDS)
    has_dashboard = any(kw in combined for kw in _DASHBOARD_KEYWORDS)
    has_followup = has_dashboard_context and any(kw in combined for kw in _FOLLOWUP_MODIFIER_KEYWORDS)

    if has_dashboard or has_followup:
        return "DASHBOARD_REQUEST"

    if has_business:
        return "BUSINESS_DATA"

    # 3. Short greeting / vague prompt -> clarifying question
    cleaned = re.sub(r"[^\w\s\u0900-\u097F\u0C80-\u0CFF]", "", message.lower()).strip()
    if cleaned in _AMBIGUOUS_PHRASES or len(cleaned.split()) <= 2 and any(w in cleaned for w in ("this", "that", "it", "info", "data")):
        return "AMBIGUOUS"

    # 4. Default fail-closed for unrelated general knowledge
    return "OUT_OF_SCOPE"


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
