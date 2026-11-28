import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

ALLOWED_WIDGET_TYPES = (
    "kpi",
    "line_chart",
    "bar_chart",
    "area_chart",
    "pie_chart",
    "comparison_chart",
    "table",
    "inventory_alerts",
    "forecast_chart",
    "reorder_table",
    "insight_summary",
)

ALLOWED_DATE_RANGES = (
    "last_7_days",
    "last_14_days",
    "last_30_days",
    "last_60_days",
    "last_90_days",
)

DATE_RANGE_TO_DAYS: Dict[str, int] = {
    "last_7_days": 7,
    "last_14_days": 14,
    "last_30_days": 30,
    "last_60_days": 60,
    "last_90_days": 90,
}

# Approved read-only data sources and their exact permitted fields.
DATA_SOURCE_CATALOG: Dict[str, Dict[str, Any]] = {
    "revenue_summary": {
        "kind": "summary",
        "fields": {
            "total_revenue",
            "total_orders",
            "units_sold",
            "average_order_value",
            "active_products",
            "low_stock_products",
            "total_returns",
            "resellable_returns",
            "revenue_change_pct",
            "orders_change_pct",
        },
        "currency_fields": {"total_revenue", "average_order_value"},
    },
    "daily_revenue": {
        "kind": "series",
        "fields": {"period", "revenue", "orders", "units"},
        "currency_fields": {"revenue"},
    },
    "period_comparison": {
        "kind": "series",
        "fields": {"period", "current_revenue", "previous_revenue", "current_orders", "previous_orders"},
        "currency_fields": {"current_revenue", "previous_revenue"},
    },
    "top_products": {
        "kind": "table",
        "fields": {"product_id", "sku", "name", "category", "units_sold", "revenue", "stock_quantity", "price"},
        "currency_fields": {"revenue", "price"},
    },
    "bottom_products": {
        "kind": "table",
        "fields": {"product_id", "sku", "name", "category", "units_sold", "revenue", "stock_quantity", "price"},
        "currency_fields": {"revenue", "price"},
    },
    "category_contribution": {
        "kind": "series",
        "fields": {"category", "revenue", "orders", "revenue_share_pct"},
        "currency_fields": {"revenue"},
    },
    "customer_metrics": {
        "kind": "summary",
        "fields": {
            "unique_customers",
            "repeat_customers",
            "repeat_rate_pct",
            "average_order_value",
            "purchasing_frequency",
        },
        "currency_fields": {"average_order_value"},
    },
    "inventory_alerts": {
        "kind": "table",
        "fields": {"sku", "name", "stock_quantity", "reorder_point", "price", "status"},
        "currency_fields": {"price"},
    },
    "demand_forecast": {
        "kind": "series",
        "fields": {"sku", "name", "forecast_7d_units", "current_stock", "data_sufficiency", "low_stock_risk"},
        "currency_fields": set(),
    },
    "return_analytics": {
        "kind": "table",
        "fields": {"sku", "name", "units_sold", "returned_units", "return_rate_pct", "reason", "count"},
        "currency_fields": set(),
    },
    "reorder_recommendations": {
        "kind": "table",
        "fields": {
            "sku",
            "name",
            "current_stock",
            "forecast_demand",
            "resellable_returns",
            "recommended_reorder",
            "reorder_without_returns",
            "units_saved_by_returns",
            "reason",
        },
        "currency_fields": set(),
    },
    "pricing_recommendations": {
        "kind": "table",
        "fields": {"sku", "name", "current_price", "recommended_price", "expected_margin_delta_pct", "action"},
        "currency_fields": {"current_price", "recommended_price"},
    },
    "marketing_campaigns": {
        "kind": "table",
        "fields": {"id", "title", "channel", "product_name", "status", "created_at"},
        "currency_fields": set(),
    },
}

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_DANGEROUS_URI_RE = re.compile(r"(?i)javascript:|data:text/html|onerror=|onload=")
_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def sanitize_text(val: str, max_len: int = 400) -> str:
    cleaned = _HTML_TAG_RE.sub("", val or "")
    cleaned = _DANGEROUS_URI_RE.sub("", cleaned)
    return cleaned.strip()[:max_len]


class DashboardFilters(BaseModel):
    date_range: Literal["last_7_days", "last_14_days", "last_30_days", "last_60_days", "last_90_days"] = "last_30_days"
    limit: int = Field(default=10, ge=1, le=50)
    category: Optional[str] = Field(default=None, max_length=80)

    @field_validator("category")
    @classmethod
    def clean_category(cls, v: Optional[str]) -> Optional[str]:
        return sanitize_text(v, 80) if v else None


class WidgetSpec(BaseModel):
    id: str
    type: Literal[
        "kpi",
        "line_chart",
        "bar_chart",
        "area_chart",
        "pie_chart",
        "comparison_chart",
        "table",
        "inventory_alerts",
        "forecast_chart",
        "reorder_table",
        "insight_summary",
    ]
    title: str = Field(min_length=1, max_length=120)
    subtitle: Optional[str] = Field(default=None, max_length=200)
    data_source_id: str
    field: Optional[str] = None
    format: Literal["currency", "number", "percent", "text"] = "number"
    delta_field: Optional[str] = None
    x_field: Optional[str] = None
    y_fields: List[str] = Field(default_factory=list, max_length=5)
    columns: List[str] = Field(default_factory=list, max_length=10)
    limit: Optional[int] = Field(default=None, ge=1, le=50)
    span: Literal[1, 2, 3, 4] = 2

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        if not _SAFE_ID_RE.match(v):
            raise ValueError(f"Invalid widget id '{v}': must be alphanumeric, hyphen, or underscore")
        return v

    @field_validator("title", "subtitle")
    @classmethod
    def clean_titles(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = sanitize_text(v, 200)
        if not cleaned:
            raise ValueError("Title cannot be empty after sanitization")
        return cleaned

    @model_validator(mode="after")
    def validate_bindings(self) -> "WidgetSpec":
        if self.type == "insight_summary":
            return self
        if self.data_source_id not in DATA_SOURCE_CATALOG:
            raise ValueError(f"Unauthorized data_source_id: '{self.data_source_id}'")

        allowed_fields = DATA_SOURCE_CATALOG[self.data_source_id]["fields"]

        if self.field and self.field not in allowed_fields:
            raise ValueError(f"Field '{self.field}' is not permitted for '{self.data_source_id}'")
        if self.delta_field and self.delta_field not in allowed_fields:
            raise ValueError(f"Delta field '{self.delta_field}' is not permitted for '{self.data_source_id}'")
        if self.x_field and self.x_field not in allowed_fields:
            raise ValueError(f"x_field '{self.x_field}' is not permitted for '{self.data_source_id}'")
        for yf in self.y_fields:
            if yf not in allowed_fields:
                raise ValueError(f"y_field '{yf}' is not permitted for '{self.data_source_id}'")
        for col in self.columns:
            if col not in allowed_fields:
                raise ValueError(f"Column '{col}' is not permitted for '{self.data_source_id}'")

        if self.type == "kpi" and not self.field:
            raise ValueError("KPI widget requires 'field'")
        if self.type in ("line_chart", "bar_chart", "area_chart", "pie_chart", "comparison_chart", "forecast_chart"):
            if not self.x_field or not self.y_fields:
                raise ValueError(f"Chart widget '{self.type}' requires 'x_field' and 'y_fields'")

        return self


class DashboardSpec(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    description: str = Field(default="", max_length=320)
    filters: DashboardFilters = Field(default_factory=DashboardFilters)
    layout: List[WidgetSpec] = Field(min_length=1, max_length=16)
    insights: List[str] = Field(default_factory=list, max_length=8)
    suggested_questions: List[str] = Field(default_factory=list, max_length=6)

    @field_validator("title", "description")
    @classmethod
    def clean_meta(cls, v: str) -> str:
        return sanitize_text(v, 320)

    @field_validator("insights", "suggested_questions")
    @classmethod
    def clean_list(cls, v: List[str]) -> List[str]:
        return [sanitize_text(item, 280) for item in v if sanitize_text(item, 280)]

    @model_validator(mode="after")
    def unique_widget_ids(self) -> "DashboardSpec":
        seen = set()
        for w in self.layout:
            if w.id in seen:
                raise ValueError(f"Duplicate widget id '{w.id}'")
            seen.add(w.id)
        return self


class DashboardChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    language: Literal["en", "hi", "kn"] = "en"
    conversation_id: Optional[int] = None
    current_dashboard: Optional[DashboardSpec] = None


class HydrateDashboardRequest(BaseModel):
    spec: DashboardSpec
    filters: Optional[DashboardFilters] = None


class SaveDashboardRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=320)
    spec: DashboardSpec
    conversation_id: Optional[int] = None

    @field_validator("name", "description")
    @classmethod
    def clean_name(cls, v: str) -> str:
        return sanitize_text(v, 320)


class UpdateDashboardRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=320)
    spec: Optional[DashboardSpec] = None

    @field_validator("name", "description")
    @classmethod
    def clean_fields(cls, v: Optional[str]) -> Optional[str]:
        return sanitize_text(v, 320) if v is not None else None
