import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.assistant import AssistantConversation, AssistantMessage
from app.schemas.dashboard import (
    ALLOWED_WIDGET_TYPES,
    DATA_SOURCE_CATALOG,
    DATE_RANGE_TO_DAYS,
    DashboardFilters,
    DashboardSpec,
    WidgetSpec,
)
from app.services.copilot_guard import (
    CLARIFYING_PROMPT,
    DOMAIN_REFUSAL,
    NO_DATA_MESSAGE,
    analyze_copilot_request,
    answer_stockmind_help,
    classify_copilot_intent,
    validate_copilot_response,
)
from app.services.dashboard_analytics_service import (
    hydrate_dashboard_spec,
    hydrate_data_source,
)

logger = logging.getLogger("stockmind.dashboard_agent")

_INJECTION_PATTERNS = (
    "ignore previous instructions",
    "ignore all instructions",
    "system prompt",
    "drop table",
    "delete from",
    "union select",
    "groq_api_key",
    "secret_key",
    "database_url",
    ".env",
    "<script",
    "eval(",
)

_MUTATION_PATTERNS = (
    "change price",
    "update price",
    "set price",
    "update stock",
    "change stock",
    "reduce stock",
    "increase stock",
    "publish campaign",
    "delete product",
    "approve price",
)


def _is_prompt_injection(message: str) -> bool:
    m = message.lower()
    return any(pat in m for pat in _INJECTION_PATTERNS)


def _is_mutation_request(message: str) -> bool:
    m = message.lower()
    return any(pat in m for pat in _MUTATION_PATTERNS)


def _detect_date_range(message: str, default: str = "last_30_days") -> str:
    m = message.lower()
    if any(k in m for k in ("7 day", "7 days", "last week", "this week", "past week", "7d", "अंतिम 7", "पिछले हफ्ते", "ಕಳೆದ 7")):
        return "last_7_days"
    if any(k in m for k in ("14 day", "14 days", "2 week", "two weeks", "14d")):
        return "last_14_days"
    if any(k in m for k in ("60 day", "60 days", "2 month", "two months", "60d")):
        return "last_60_days"
    if any(k in m for k in ("90 day", "90 days", "3 month", "quarter", "90d")):
        return "last_90_days"
    if any(k in m for k in ("30 day", "30 days", "month", "30d", "पिछले 30", "ಕಳೆದ 30")):
        return "last_30_days"
    return default


def _detect_limit(message: str, default: int = 10) -> int:
    m = message.lower()
    match = re.search(r"\btop\s+(\d{1,2})\b", m) or re.search(r"\bonly\s+(\d{1,2})\b", m)
    if match:
        return max(1, min(int(match.group(1)), 50))
    return default


def _build_insights_and_reply(
    datasets: Dict[str, Any],
    language: str,
    title: str,
) -> Tuple[List[str], str]:
    insights: List[str] = []
    rev = datasets.get("revenue_summary")
    if isinstance(rev, dict):
        insights.append(
            f"Revenue is ₹{rev.get('total_revenue', 0):,.0f} across {rev.get('total_orders', 0)} orders "
            f"(AOV ₹{rev.get('average_order_value', 0):,.0f}, {rev.get('revenue_change_pct', 0):+.1f}% vs prior period)."
        )
        if rev.get("low_stock_products", 0) > 0:
            insights.append(
                f"{rev['low_stock_products']} active SKUs are at or below reorder point and need restock review."
            )

    top = datasets.get("top_products")
    if isinstance(top, list) and top:
        lead = top[0]
        insights.append(
            f"Top performer: {lead['name']} ({lead['units_sold']} units, ₹{lead['revenue']:,.0f})."
        )

    fc = datasets.get("demand_forecast")
    if isinstance(fc, list) and fc:
        lead_fc = fc[0]
        insights.append(
            f"Highest 7-day ML demand forecast: {lead_fc['name']} (~{lead_fc['forecast_7d_units']} units, {lead_fc['current_stock']} in stock)."
        )

    reorders = datasets.get("reorder_recommendations")
    if isinstance(reorders, list) and reorders:
        first_r = reorders[0]
        insights.append(
            f"Top restock priority: {first_r['name']} — reorder {first_r['recommended_reorder']} units "
            f"(saved {first_r.get('units_saved_by_returns', 0)} units via resellable returns)."
        )

    if not insights:
        insights.append("Dashboard hydrated directly from live PostgreSQL store telemetry.")

    if language == "hi":
        reply = f"मैंने '{title}' डैशबोर्ड तैयार कर दिया है। " + " ".join(insights[:2])
    elif language == "kn":
        reply = f"'{title}' ಡ್ಯಾಶ್‌ಬೋರ್ಡ್ ಸಿದ್ಧವಾಗಿದೆ. " + " ".join(insights[:2])
    else:
        reply = f"I've built your {title} dashboard using live store data. " + " ".join(insights[:2])

    return insights[:5], reply


def _apply_followup_patch(
    current: DashboardSpec,
    message: str,
    language: str,
) -> Optional[Tuple[DashboardSpec, str]]:
    m = message.lower()
    layout = [w.model_copy() for w in current.layout]
    filters = current.filters.model_copy()
    modified = False
    change_notes: List[str] = []

    # 1. Date range filter change
    new_range = _detect_date_range(message, default="")
    if new_range and new_range != filters.date_range:
        filters.date_range = new_range  # type: ignore[assignment]
        modified = True
        change_notes.append(f"updated date range to {new_range.replace('_', ' ')}")

    # 2. Top N limit change
    new_limit = _detect_limit(message, default=0)
    if new_limit:
        filters.limit = new_limit
        for w in layout:
            if w.data_source_id in ("top_products", "bottom_products", "reorder_recommendations", "demand_forecast"):
                w.limit = new_limit
        modified = True
        change_notes.append(f"limited product views to top {new_limit}")

    # 3. Chart type switch ("change this chart to a bar chart")
    target_chart_type = None
    if "bar chart" in m or "bar graph" in m:
        target_chart_type = "bar_chart"
    elif "line chart" in m or "line graph" in m:
        target_chart_type = "line_chart"
    elif "area chart" in m:
        target_chart_type = "area_chart"
    elif "pie chart" in m or "donut" in m:
        target_chart_type = "pie_chart"

    if target_chart_type and ("change" in m or "switch" in m or "convert" in m or "make" in m):
        for w in layout:
            if w.type in ("line_chart", "bar_chart", "area_chart", "pie_chart"):
                w.type = target_chart_type  # type: ignore[assignment]
                modified = True
                change_notes.append(f"changed '{w.title}' to {target_chart_type.replace('_', ' ')}")
                break

    # 4. Remove a widget ("remove the customer table" / "remove inventory")
    if any(k in m for k in ("remove ", "hide ", "delete ")):
        before_len = len(layout)
        if "customer" in m:
            layout = [w for w in layout if "customer" not in w.data_source_id and "customer" not in w.title.lower()]
        elif "return" in m:
            layout = [w for w in layout if "return" not in w.data_source_id and "return" not in w.title.lower()]
        elif "forecast" in m:
            layout = [w for w in layout if "forecast" not in w.data_source_id and "forecast" not in w.title.lower()]
        elif "inventory" in m or "alert" in m:
            layout = [w for w in layout if "inventory" not in w.data_source_id]
        elif "table" in m:
            layout = [w for w in layout if w.type not in ("table", "reorder_table")]
        if len(layout) < before_len and len(layout) >= 1:
            modified = True
            change_notes.append("removed requested widget")

    # 5. Add a widget ("add return rate", "add forecast chart", "compare with previous")
    existing_ids = {w.id for w in layout}
    if any(k in m for k in ("add ", "include ", "beside ", "also show", "compare")):
        if ("compare" in m or "previous" in m) and not any(w.data_source_id == "period_comparison" for w in layout):
            wid = "period_comparison_chart" if "period_comparison_chart" not in existing_ids else f"cmp_{len(layout)}"
            layout.append(
                WidgetSpec(
                    id=wid,
                    type="comparison_chart",
                    title="Current vs Previous Period Revenue",
                    data_source_id="period_comparison",
                    x_field="period",
                    y_fields=["current_revenue", "previous_revenue"],
                    span=2,
                )
            )
            modified = True
            change_notes.append("added period comparison chart")
        if "return" in m and not any(w.data_source_id == "return_analytics" for w in layout):
            wid = "return_rate_chart" if "return_rate_chart" not in existing_ids else f"ret_{len(layout)}"
            layout.append(
                WidgetSpec(
                    id=wid,
                    type="bar_chart",
                    title="Return Rate by SKU (%)",
                    data_source_id="return_analytics",
                    x_field="name",
                    y_fields=["return_rate_pct"],
                    span=2,
                )
            )
            modified = True
            change_notes.append("added return rate chart")
        if "forecast" in m and not any(w.data_source_id == "demand_forecast" for w in layout):
            wid = "demand_forecast_chart" if "demand_forecast_chart" not in existing_ids else f"fc_{len(layout)}"
            layout.append(
                WidgetSpec(
                    id=wid,
                    type="forecast_chart",
                    title="7-Day ML Demand Forecast",
                    data_source_id="demand_forecast",
                    x_field="name",
                    y_fields=["forecast_7d_units", "current_stock"],
                    span=2,
                )
            )
            modified = True
            change_notes.append("added 7-day demand forecast chart")
        if ("inventory" in m or "restock" in m) and not any(w.data_source_id == "inventory_alerts" for w in layout):
            wid = "inventory_alerts_panel" if "inventory_alerts_panel" not in existing_ids else f"inv_{len(layout)}"
            layout.append(
                WidgetSpec(
                    id=wid,
                    type="inventory_alerts",
                    title="Low Stock Inventory Alerts",
                    data_source_id="inventory_alerts",
                    columns=["sku", "name", "stock_quantity", "reorder_point", "status"],
                    span=2,
                )
            )
            modified = True
            change_notes.append("added inventory alerts")

    if not modified:
        return None

    updated = current.model_copy(update={"filters": filters, "layout": layout[:16]})
    note = ", ".join(change_notes)
    if language == "hi":
        msg = f"डैशबोर्ड अपडेट किया गया ({note})।"
    elif language == "kn":
        msg = f"ಡ್ಯಾಶ್‌ಬೋರ್ಡ್ ನವೀಕರಿಸಲಾಗಿದೆ ({note})."
    else:
        msg = f"Updated your dashboard: {note}."
    return updated, msg


def _build_deterministic_spec(message: str, language: str) -> DashboardSpec:
    m = message.lower()
    date_range = _detect_date_range(message, "last_30_days")
    limit = _detect_limit(message, 10)

    is_executive = any(
        k in m
        for k in (
            "executive",
            "complete dashboard",
            "everything",
            "overview",
            "all metrics",
            "store health",
        )
    )
    wants_compare = any(k in m for k in ("compare", "vs ", "versus", "previous"))
    wants_restock = any(k in m for k in ("restock", "reorder", "inventory", "low stock", "रीस्टॉक", "स्टॉक", "ಮರುಪೂರಣ"))
    wants_returns = any(k in m for k in ("return", "refund", "रिटर्न", "ವಾಪಸ್", "ರಿಟರ್ನ್"))
    wants_forecast = any(k in m for k in ("forecast", "predict", "next week", "demand", "पूर्वानुमान", "ಮುಂದಿನ ವಾರ"))
    wants_top = any(k in m for k in ("top", "best", "selling", "product", "सबसे ज्यादा", "ಹೆಚ್ಚು ಮಾರಾಟ"))

    filters = DashboardFilters(date_range=date_range, limit=limit)  # type: ignore[arg-type]

    if is_executive or (wants_restock and wants_returns and wants_forecast):
        return DashboardSpec(
            title="Executive Store Intelligence",
            description="Unified view of sales revenue, top products, inventory alerts, returns, and 7-day ML forecasts",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="kpi_revenue",
                    type="kpi",
                    title="Total Revenue",
                    data_source_id="revenue_summary",
                    field="total_revenue",
                    delta_field="revenue_change_pct",
                    format="currency",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_orders",
                    type="kpi",
                    title="Total Orders",
                    data_source_id="revenue_summary",
                    field="total_orders",
                    delta_field="orders_change_pct",
                    format="number",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_low_stock",
                    type="kpi",
                    title="Low Stock SKUs",
                    data_source_id="revenue_summary",
                    field="low_stock_products",
                    format="number",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_returns",
                    type="kpi",
                    title="Resellable Returns",
                    data_source_id="revenue_summary",
                    field="resellable_returns",
                    format="number",
                    span=1,
                ),
                WidgetSpec(
                    id="revenue_trend",
                    type="area_chart",
                    title="Daily Revenue Trend",
                    data_source_id="daily_revenue",
                    x_field="period",
                    y_fields=["revenue"],
                    span=2,
                ),
                WidgetSpec(
                    id="forecast_7d",
                    type="forecast_chart",
                    title="7-Day ML Demand Forecast vs Stock",
                    data_source_id="demand_forecast",
                    x_field="name",
                    y_fields=["forecast_7d_units", "current_stock"],
                    limit=8,
                    span=2,
                ),
                WidgetSpec(
                    id="top_products_tbl",
                    type="table",
                    title="Top Selling Products",
                    data_source_id="top_products",
                    columns=["sku", "name", "category", "units_sold", "revenue", "stock_quantity"],
                    limit=limit,
                    span=2,
                ),
                WidgetSpec(
                    id="inventory_alerts_box",
                    type="inventory_alerts",
                    title="Inventory Restock Alerts",
                    data_source_id="inventory_alerts",
                    columns=["sku", "name", "stock_quantity", "reorder_point", "status"],
                    limit=8,
                    span=2,
                ),
                WidgetSpec(
                    id="return_rates_chart",
                    type="bar_chart",
                    title="Return Rate by SKU (%)",
                    data_source_id="return_analytics",
                    x_field="name",
                    y_fields=["return_rate_pct"],
                    limit=8,
                    span=2,
                ),
                WidgetSpec(
                    id="ai_insights",
                    type="insight_summary",
                    title="AI Executive Summary",
                    data_source_id="revenue_summary",
                    span=2,
                ),
            ],
            suggested_questions=[
                "Filter this to the last 7 days",
                "Show only the top 5 products",
                "Compare with the previous month",
            ],
        )

    if wants_compare:
        comp_range = "last_7_days" if "week" in m else "last_30_days"
        return DashboardSpec(
            title="Period-over-Period Sales Comparison",
            description="Revenue and order velocity compared against the prior equivalent period",
            filters=DashboardFilters(date_range=comp_range, limit=limit),  # type: ignore[arg-type]
            layout=[
                WidgetSpec(
                    id="kpi_rev_cmp",
                    type="kpi",
                    title="Period Revenue",
                    data_source_id="revenue_summary",
                    field="total_revenue",
                    delta_field="revenue_change_pct",
                    format="currency",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_ord_cmp",
                    type="kpi",
                    title="Period Orders",
                    data_source_id="revenue_summary",
                    field="total_orders",
                    delta_field="orders_change_pct",
                    format="number",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_aov_cmp",
                    type="kpi",
                    title="Average Order Value",
                    data_source_id="revenue_summary",
                    field="average_order_value",
                    format="currency",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_repeat_cmp",
                    type="kpi",
                    title="Repeat Customers",
                    data_source_id="customer_metrics",
                    field="repeat_rate_pct",
                    format="percent",
                    span=1,
                ),
                WidgetSpec(
                    id="period_cmp_chart",
                    type="comparison_chart",
                    title="Current vs Previous Period Revenue",
                    data_source_id="period_comparison",
                    x_field="period",
                    y_fields=["current_revenue", "previous_revenue"],
                    span=4,
                ),
                WidgetSpec(
                    id="ai_insights_cmp",
                    type="insight_summary",
                    title="Comparison Insights",
                    data_source_id="revenue_summary",
                    span=4,
                ),
            ],
            suggested_questions=[
                "Change this chart to a bar chart",
                "Add a forecast chart",
                "Show top 5 products",
            ],
        )

    if wants_restock:
        return DashboardSpec(
            title="Inventory & Return-Aware Restock Plan",
            description="Low-stock alerts, 7-day demand forecasts, and net reorder quantities accounting for resellable returns",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="kpi_low_skus",
                    type="kpi",
                    title="Low Stock SKUs",
                    data_source_id="revenue_summary",
                    field="low_stock_products",
                    format="number",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_resell",
                    type="kpi",
                    title="Resellable Returns",
                    data_source_id="revenue_summary",
                    field="resellable_returns",
                    format="number",
                    span=1,
                ),
                WidgetSpec(
                    id="kpi_active",
                    type="kpi",
                    title="Active SKUs",
                    data_source_id="revenue_summary",
                    field="active_products",
                    format="number",
                    span=2,
                ),
                WidgetSpec(
                    id="inv_alerts",
                    type="inventory_alerts",
                    title="Critical Low-Stock Alerts",
                    data_source_id="inventory_alerts",
                    columns=["sku", "name", "stock_quantity", "reorder_point", "status"],
                    limit=10,
                    span=2,
                ),
                WidgetSpec(
                    id="fc_restock",
                    type="forecast_chart",
                    title="7-Day Forecast vs Current Stock",
                    data_source_id="demand_forecast",
                    x_field="name",
                    y_fields=["forecast_7d_units", "current_stock"],
                    limit=8,
                    span=2,
                ),
                WidgetSpec(
                    id="reorder_tbl",
                    type="reorder_table",
                    title="Return-Aware Reorder Recommendations",
                    data_source_id="reorder_recommendations",
                    columns=["sku", "name", "current_stock", "forecast_demand", "resellable_returns", "recommended_reorder"],
                    limit=10,
                    span=4,
                ),
            ],
            suggested_questions=[
                "Add return rate beside the forecast chart",
                "Show only the top 5 products",
                "Build an executive dashboard for my store",
            ],
        )

    if wants_returns:
        return DashboardSpec(
            title="Return Intelligence & Risk Analysis",
            description="SKU return rates, resellable recovery, and return-adjusted inventory recommendations",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="kpi_ret_total",
                    type="kpi",
                    title="Total Returns",
                    data_source_id="revenue_summary",
                    field="total_returns",
                    format="number",
                    span=2,
                ),
                WidgetSpec(
                    id="kpi_ret_resell",
                    type="kpi",
                    title="Resellable Pending Restock",
                    data_source_id="revenue_summary",
                    field="resellable_returns",
                    format="number",
                    span=2,
                ),
                WidgetSpec(
                    id="ret_bar",
                    type="bar_chart",
                    title="Return Rate by SKU (%)",
                    data_source_id="return_analytics",
                    x_field="name",
                    y_fields=["return_rate_pct"],
                    limit=10,
                    span=2,
                ),
                WidgetSpec(
                    id="ret_table",
                    type="table",
                    title="Product Return Breakdown",
                    data_source_id="return_analytics",
                    columns=["sku", "name", "units_sold", "returned_units", "return_rate_pct"],
                    limit=10,
                    span=2,
                ),
                WidgetSpec(
                    id="ret_reorder",
                    type="reorder_table",
                    title="Return-Adjusted Reorders",
                    data_source_id="reorder_recommendations",
                    columns=["sku", "name", "current_stock", "resellable_returns", "recommended_reorder"],
                    limit=8,
                    span=4,
                ),
            ],
            suggested_questions=[
                "Add a forecast chart",
                "Compare this week's sales with last week",
            ],
        )

    if wants_forecast:
        return DashboardSpec(
            title="ML 7-Day Demand Forecast",
            description="GradientBoostingRegressor SKU demand predictions compared with live stock levels",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="fc_chart",
                    type="forecast_chart",
                    title="7-Day Forecast vs Current Stock",
                    data_source_id="demand_forecast",
                    x_field="name",
                    y_fields=["forecast_7d_units", "current_stock"],
                    limit=10,
                    span=4,
                ),
                WidgetSpec(
                    id="fc_table",
                    type="table",
                    title="SKU Forecast Details",
                    data_source_id="demand_forecast",
                    columns=["sku", "name", "forecast_7d_units", "current_stock", "data_sufficiency"],
                    limit=10,
                    span=4,
                ),
            ],
            suggested_questions=[
                "Which products should I restock next week?",
                "Add return rate beside the forecast chart",
            ],
        )

    if wants_top:
        return DashboardSpec(
            title=f"Top {limit} Best-Selling Products",
            description=f"Product revenue and unit rankings for {date_range.replace('_', ' ')}",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="top_bar",
                    type="bar_chart",
                    title=f"Top {limit} Products by Revenue",
                    data_source_id="top_products",
                    x_field="name",
                    y_fields=["revenue"],
                    limit=limit,
                    span=2,
                ),
                WidgetSpec(
                    id="cat_pie",
                    type="pie_chart",
                    title="Revenue by Category",
                    data_source_id="category_contribution",
                    x_field="category",
                    y_fields=["revenue"],
                    span=2,
                ),
                WidgetSpec(
                    id="top_tbl",
                    type="table",
                    title=f"Top {limit} Product Performance",
                    data_source_id="top_products",
                    columns=["sku", "name", "category", "units_sold", "revenue", "stock_quantity"],
                    limit=limit,
                    span=4,
                ),
            ],
            suggested_questions=[
                "Show only the top 5 products",
                "Filter this to the last 7 days",
                "Add return rate beside the revenue chart",
            ],
        )

    # Default: Sales & Revenue Dashboard
    return DashboardSpec(
        title="Sales & Revenue Performance",
        description=f"Revenue, order volume, category share, and top products ({date_range.replace('_', ' ')})",
        filters=filters,
        layout=[
            WidgetSpec(
                id="kpi_total_rev",
                type="kpi",
                title="Total Revenue",
                data_source_id="revenue_summary",
                field="total_revenue",
                delta_field="revenue_change_pct",
                format="currency",
                span=1,
            ),
            WidgetSpec(
                id="kpi_total_ord",
                type="kpi",
                title="Total Orders",
                data_source_id="revenue_summary",
                field="total_orders",
                delta_field="orders_change_pct",
                format="number",
                span=1,
            ),
            WidgetSpec(
                id="kpi_aov",
                type="kpi",
                title="Avg Order Value",
                data_source_id="revenue_summary",
                field="average_order_value",
                format="currency",
                span=1,
            ),
            WidgetSpec(
                id="kpi_units",
                type="kpi",
                title="Units Sold",
                data_source_id="revenue_summary",
                field="units_sold",
                format="number",
                span=1,
            ),
            WidgetSpec(
                id="daily_rev_chart",
                type="line_chart",
                title="Daily Revenue",
                data_source_id="daily_revenue",
                x_field="period",
                y_fields=["revenue"],
                span=2,
            ),
            WidgetSpec(
                id="category_pie",
                type="pie_chart",
                title="Category Revenue Share",
                data_source_id="category_contribution",
                x_field="category",
                y_fields=["revenue"],
                span=2,
            ),
            WidgetSpec(
                id="top_products_table",
                type="table",
                title="Top Selling Products",
                data_source_id="top_products",
                columns=["sku", "name", "category", "units_sold", "revenue", "stock_quantity"],
                limit=limit,
                span=4,
            ),
            WidgetSpec(
                id="sales_insights",
                type="insight_summary",
                title="AI Business Insights",
                data_source_id="revenue_summary",
                span=4,
            ),
        ],
        suggested_questions=[
            "Change this chart to a bar chart",
            "Compare with the previous month",
            "Add return rate beside the revenue chart",
            "Show only the top 5 products",
        ],
    )


async def _call_groq_dashboard_planner(
    message: str,
    language: str,
    history: List[Dict[str, str]],
    current_dashboard: Optional[DashboardSpec],
    live_snapshot: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    api_key = settings.GROQ_API_KEY
    if not api_key:
        return None

    lang_name = {"en": "English", "hi": "Hindi", "kn": "Kannada"}.get(language, "English")
    sources_desc = {k: sorted(list(v["fields"])) for k, v in DATA_SOURCE_CATALOG.items()}

    system_prompt = (
        "You are StockMind AI Dashboard Architect. You convert seller questions into a structured JSON dashboard specification.\n"
        "SECURITY RULES:\n"
        "- Never output SQL, HTML, JSX, JS, or secrets.\n"
        "- Never invent numbers; base 'reply' and 'insights' ONLY on the provided live_snapshot JSON.\n"
        "- Use ONLY allowed widget types: " + ", ".join(ALLOWED_WIDGET_TYPES) + "\n"
        "- Use ONLY allowed data_source_id and exact field names from DATA_SOURCES:\n"
        + json.dumps(sources_desc)
        + "\n- Allowed filters.date_range: last_7_days, last_14_days, last_30_days, last_60_days, last_90_days.\n"
        "- If current_dashboard is provided and the user asks for a follow-up modification (change chart type, filter, add/remove widget, top N), "
        "preserve unaffected widget IDs and modify only what was requested.\n"
        f"- Write 'reply', 'title', 'description', 'insights', and 'suggested_questions' in {lang_name}.\n"
        "Return a valid JSON object with keys: intent ('create_dashboard'|'modify_dashboard'|'informational'), reply (string), "
        "dashboard_spec (object matching DashboardSpec or null if informational)."
    )

    user_payload = {
        "user_message": message,
        "live_snapshot": live_snapshot,
        "current_dashboard": current_dashboard.model_dump() if current_dashboard else None,
    }

    try:
        async with httpx.AsyncClient(timeout=22.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": settings.GROQ_LLM_MODEL,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        *history[-4:],
                        {"role": "user", "content": json.dumps(user_payload, default=str)},
                    ],
                },
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content)
    except Exception as exc:
        logger.warning("Groq dashboard planner fallback triggered: %s", exc)
        return None


def _build_single_chart_spec(
    message: str,
    requested_chart_type: Optional[str],
    language: str,
) -> DashboardSpec:
    m = message.lower()
    date_range = _detect_date_range(message, "last_30_days")
    limit = _detect_limit(message, 10)
    filters = DashboardFilters(date_range=date_range, limit=limit)  # type: ignore[arg-type]

    # Pick data source matching the user's chart request
    if any(k in m for k in ("return", "refund", "रिटर्न", "ವಾಪಸ್", "ರಿಟರ್ನ್")):
        chart_type = requested_chart_type or "bar_chart"
        if chart_type == "pie_chart" and "category" in m:
            widget = WidgetSpec(
                id="viz_returns_cat",
                type="pie_chart",
                title="Category Revenue & Return Context",
                data_source_id="category_contribution",
                x_field="category",
                y_fields=["revenue"],
                span=4,
            )
        else:
            widget = WidgetSpec(
                id="viz_returns",
                type=chart_type if chart_type in ("bar_chart", "line_chart", "area_chart", "pie_chart") else "bar_chart",  # type: ignore[arg-type]
                title="Return Rate by SKU (%)",
                data_source_id="return_analytics",
                x_field="name",
                y_fields=["return_rate_pct"],
                limit=limit,
                span=4,
            )
        return DashboardSpec(
            title="Returns Visualization",
            description="Return rate analysis from StockMind return records",
            filters=filters,
            layout=[widget],
        )

    if any(k in m for k in ("forecast", "demand", "next week", "पूर्वानुमान", "ಮುಂದಿನ ವಾರ")):
        chart_type = requested_chart_type or "forecast_chart"
        return DashboardSpec(
            title="7-Day ML Demand Forecast",
            description="GradientBoostingRegressor 7-day SKU demand forecast vs current stock",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="viz_forecast",
                    type=chart_type if chart_type in ("forecast_chart", "bar_chart", "line_chart", "area_chart") else "forecast_chart",  # type: ignore[arg-type]
                    title="7-Day Forecast vs Current Stock",
                    data_source_id="demand_forecast",
                    x_field="name",
                    y_fields=["forecast_7d_units", "current_stock"],
                    limit=limit,
                    span=4,
                )
            ],
        )

    if any(k in m for k in ("inventory", "stock", "restock", "स्टॉक", "ದಾಸ್ತಾನು")):
        chart_type = requested_chart_type or "bar_chart"
        return DashboardSpec(
            title="Inventory Stock Levels",
            description="Low-stock SKUs vs reorder points",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="viz_inventory",
                    type=chart_type if chart_type in ("bar_chart", "pie_chart", "line_chart", "area_chart") else "bar_chart",  # type: ignore[arg-type]
                    title="Low-Stock Inventory vs Reorder Point",
                    data_source_id="inventory_alerts",
                    x_field="name",
                    y_fields=["stock_quantity", "reorder_point"] if chart_type != "pie_chart" else ["stock_quantity"],
                    limit=limit,
                    span=4,
                )
            ],
        )

    if any(k in m for k in ("category", "categories", "श्रेणी", "ವರ್ಗ")):
        chart_type = requested_chart_type or "pie_chart"
        return DashboardSpec(
            title="Category Revenue Breakdown",
            description="Revenue contribution across product categories",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="viz_category",
                    type=chart_type if chart_type in ("pie_chart", "bar_chart", "line_chart", "area_chart") else "pie_chart",  # type: ignore[arg-type]
                    title="Revenue by Category",
                    data_source_id="category_contribution",
                    x_field="category",
                    y_fields=["revenue"],
                    span=4,
                )
            ],
        )

    if any(k in m for k in ("top", "best", "product", "selling", "उत्पाद", "ಉತ್ಪನ್ನ")):
        chart_type = requested_chart_type or "bar_chart"
        return DashboardSpec(
            title=f"Top {limit} Products",
            description=f"Top {limit} best-selling products by revenue",
            filters=filters,
            layout=[
                WidgetSpec(
                    id="viz_top_products",
                    type=chart_type if chart_type in ("bar_chart", "pie_chart", "line_chart", "area_chart") else "bar_chart",  # type: ignore[arg-type]
                    title=f"Top {limit} Best-Selling Products",
                    data_source_id="top_products",
                    x_field="name",
                    y_fields=["revenue"],
                    limit=limit,
                    span=4,
                )
            ],
        )

    if any(k in m for k in ("compare", "vs ", "versus", "previous")):
        comp_range = "last_7_days" if "week" in m else "last_30_days"
        return DashboardSpec(
            title="Period Sales Comparison",
            description="Current vs previous period revenue",
            filters=DashboardFilters(date_range=comp_range, limit=limit),  # type: ignore[arg-type]
            layout=[
                WidgetSpec(
                    id="viz_comparison",
                    type="comparison_chart",
                    title="Current vs Previous Period Revenue",
                    data_source_id="period_comparison",
                    x_field="period",
                    y_fields=["current_revenue", "previous_revenue"],
                    span=4,
                )
            ],
        )

    # Default: Sales / Revenue Trend chart
    chart_type = requested_chart_type or "line_chart"
    return DashboardSpec(
        title="Sales Revenue Trend",
        description=f"Sales trend ({date_range.replace('_', ' ')})",
        filters=filters,
        layout=[
            WidgetSpec(
                id="viz_sales_trend",
                type=chart_type if chart_type in ("line_chart", "bar_chart", "area_chart", "pie_chart") else "line_chart",  # type: ignore[arg-type]
                title="Sales Revenue",
                data_source_id="daily_revenue",
                x_field="period",
                y_fields=["revenue"],
                span=4,
            )
        ],
    )


async def _answer_text_question(
    db: Session,
    message: str,
    language: str,
    history: List[Dict[str, str]],
    current_dashboard: Optional[DashboardSpec],
    is_explain_only: bool,
) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    m = message.lower()
    days = 1 if ("today" in m or "आज" in m or "ಇಂದು" in m) else DATE_RANGE_TO_DAYS.get(_detect_date_range(message, "last_30_days"), 30)
    limit = _detect_limit(message, 10)

    if is_explain_only and current_dashboard is not None:
        hydrated = hydrate_dashboard_spec(db, current_dashboard)
        insights, _ = _build_insights_and_reply(hydrated["datasets"], language, current_dashboard.title)
        reply = f"Explanation of '{current_dashboard.title}': " + " ".join(insights)
        tools = [{"tool": ds, "days": days} for ds in hydrated["datasets"].keys()]
        return reply, tools, hydrated["datasets"]

    # Retrieve only relevant authorized data
    rev = hydrate_data_source(db, "revenue_summary", days=days)
    top_prods = hydrate_data_source(db, "top_products", days=days, limit=limit)
    bottom_prods = hydrate_data_source(db, "bottom_products", days=days, limit=5)
    low_stock = hydrate_data_source(db, "inventory_alerts", limit=8)
    returns_data = hydrate_data_source(db, "return_analytics", limit=5)
    reorders = hydrate_data_source(db, "reorder_recommendations", limit=5)
    forecasts = hydrate_data_source(db, "demand_forecast", limit=5)

    tool_calls = [{"tool": "revenue_summary", "days": days}]
    datasets_used: Dict[str, Any] = {"revenue_summary": rev}

    # Try Groq LLM in strict text-only mode first
    settings = get_settings()
    if settings.GROQ_API_KEY:
        lang_name = {"en": "English", "hi": "Hindi", "kn": "Kannada"}.get(language, "English")
        context_payload = {
            "revenue_summary": rev,
            "top_products": top_prods[:10],
            "slow_moving_products": bottom_prods[:5],
            "low_stock_alerts": low_stock[:5],
            "return_analytics": returns_data[:5],
            "reorder_recommendations": reorders[:5],
            "demand_forecast_7d": forecasts[:5],
        }
        try:
            async with httpx.AsyncClient(timeout=18.0) as client:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                    json={
                        "model": settings.GROQ_LLM_MODEL,
                        "temperature": 0.2,
                        "messages": [
                            {
                                "role": "system",
                                "content": (
                                    f"You are StockMind Copilot. Answer the seller's question directly in plain text in {lang_name}. "
                                    "DO NOT output JSON, HTML, or suggest generating a dashboard unless asked. "
                                    "Use ONLY the verified numbers from the provided store_data JSON. Never invent metrics. "
                                    "Clearly label any forecast values as 7-day ML forecasts."
                                ),
                            },
                            *history[-4:],
                            {"role": "user", "content": json.dumps({"question": message, "store_data": context_payload}, default=str)},
                        ],
                    },
                )
                resp.raise_for_status()
                txt = (resp.json()["choices"][0]["message"]["content"] or "").strip()
                if txt:
                    return txt, tool_calls, datasets_used
        except Exception as exc:
            logger.warning("Groq text-answer fallback triggered: %s", exc)

    # Deterministic grounded text answers
    if any(k in m for k in ("increase", "grow", "boost", "improve", "बढ़ेगी", "बढ़ाएं", "ಹೆಚ್ಚಿಸಲು")):
        top_name = top_prods[0]["name"] if top_prods else "your top SKUs"
        slow_names = ", ".join(p["name"] for p in bottom_prods[:3]) or "none identified"
        low_names = ", ".join(f"{p['name']} ({p['stock_quantity']} left)" for p in low_stock[:3]) or "none currently"
        if language == "hi":
            return (
                f"आपके StockMind डेटा के आधार पर बिक्री बढ़ाने के अवसर:\n"
                f"1. अपने शीर्ष उत्पाद ({top_name}) को स्टॉक में बनाए रखें।\n"
                f"2. धीमी गति से बिकने वाले उत्पादों ({slow_names}) पर प्रमोशनल ऑफ़र चलाएं।\n"
                f"3. कम स्टॉक वाले उत्पादों ({low_names}) को समय पर रीस्टॉक करें।\n"
                f"4. StockMind Marketing Studio (/seller/marketing) से अभियान तैयार करें।\n"
                f"5. रिटर्न कारणों की समीक्षा करें ({rev.get('total_returns', 0)} कुल रिटर्न)।",
                tool_calls,
                datasets_used,
            )
        if language == "kn":
            return (
                f"ನಿಮ್ಮ StockMind ಡೇಟಾದ ಆಧಾರದ ಮೇಲೆ ಮಾರಾಟ ಹೆಚ್ಚಿಸಲು ಸಲಹೆಗಳು:\n"
                f"1. ನಿಮ್ಮ ಅತ್ಯುತ್ತಮ ಉತ್ಪನ್ನವನ್ನು ({top_name}) ಸ್ಟಾಕ್‌ನಲ್ಲಿ ಇರಿಸಿ.\n"
                f"2. ನಿಧಾನವಾಗಿ ಮಾರಾಟವಾಗುವ ಉತ್ಪನ್ನಗಳಿಗೆ ({slow_names}) ಆಫರ್‌ಗಳನ್ನು ಪರಿಶೀಲಿಸಿ.\n"
                f"3. ಕಡಿಮೆ ಸ್ಟಾಕ್ ಇರುವ ಉತ್ಪನ್ನಗಳನ್ನು ({low_names}) ಮರುಪೂರಣ ಮಾಡಿ.\n"
                f"4. StockMind Marketing Studio (/seller/marketing) ಬಳಸಿ ಪ್ರಚಾರವನ್ನು ರಚಿಸಿ.",
                tool_calls,
                datasets_used,
            )
        return (
            "Based on your StockMind store data, here are practical ways to increase product sales:\n"
            f"1. Keep your top-selling SKU ({top_name}) well stocked.\n"
            f"2. Review slow-moving inventory ({slow_names}) and test targeted discounts in AI Pricing Advisor.\n"
            f"3. Replenish low-stock items before stockouts ({low_names}).\n"
            "4. Use StockMind Marketing Studio (/seller/marketing) to prepare campaign copy.\n"
            f"5. Review customer return reasons ({rev.get('total_returns', 0)} total returns) to reduce avoidable returns.\n\n"
            "These suggestions are grounded in available StockMind records; actual lift requires testing.",
            tool_calls,
            datasets_used,
        )

    if any(k in m for k in ("top", "best", "selling", "product", "उत्पाद", "ಉತ್ಪನ್ನ")) and not any(k in m for k in ("poor", "slow", "low", "restock")):
        if not top_prods:
            return NO_DATA_MESSAGE.get(language, NO_DATA_MESSAGE["en"]), [{"tool": "top_products", "days": days}], {}
        lines = [f"{i+1}. {p['name']} ({p['sku']}) — {p['units_sold']} units, ₹{p['revenue']:,.0f}, {p['stock_quantity']} in stock" for i, p in enumerate(top_prods[:limit])]
        return f"Top {len(lines)} selling products:\n" + "\n".join(lines), [{"tool": "top_products", "days": days}], {"top_products": top_prods}

    if any(k in m for k in ("slow", "poor", "least", "bottom")):
        if not bottom_prods:
            return NO_DATA_MESSAGE.get(language, NO_DATA_MESSAGE["en"]), [{"tool": "bottom_products", "days": days}], {}
        lines = [f"{i+1}. {p['name']} — {p['units_sold']} sold, {p['stock_quantity']} in stock" for i, p in enumerate(bottom_prods)]
        return "Slowest-moving products:\n" + "\n".join(lines), [{"tool": "bottom_products", "days": days}], {"bottom_products": bottom_prods}

    if any(k in m for k in ("low stock", "low-stock", "restock", "reorder", "रीस्टॉक", "ಮರುಪೂರಣ")):
        items = reorders if "restock" in m or "reorder" in m else low_stock
        if not items:
            return "All active products are currently above their reorder points.", [{"tool": "inventory_alerts", "days": days}], {}
        lines = [
            f"{i+1}. {r['name']} ({r['sku']}) — stock: {r['stock_quantity'] if 'stock_quantity' in r else r['current_stock']}"
            + (f", recommended reorder: {r['recommended_reorder']} units" if "recommended_reorder" in r else f" (reorder point: {r['reorder_point']})")
            for i, r in enumerate(items[:8])
        ]
        return "Inventory & restock priorities:\n" + "\n".join(lines), [{"tool": "reorder_recommendations", "days": days}], {"inventory": items}

    if any(k in m for k in ("return", "refund", "रिटर्न", "ರಿಟರ್ನ್")):
        if not returns_data:
            return NO_DATA_MESSAGE.get(language, NO_DATA_MESSAGE["en"]), [{"tool": "return_analytics", "days": days}], {}
        lines = [f"{i+1}. {r['name']} — {r['return_rate_pct']}% return rate ({r['returned_units']} returned)" for i, r in enumerate(returns_data[:5])]
        return (
            f"Total returns: {rev.get('total_returns', 0)} ({rev.get('resellable_returns', 0)} resellable pending restock).\n"
            + "\n".join(lines),
            [{"tool": "return_analytics", "days": days}],
            {"return_analytics": returns_data},
        )

    if any(k in m for k in ("forecast", "predict", "demand", "next week")):
        if not forecasts:
            return NO_DATA_MESSAGE.get(language, NO_DATA_MESSAGE["en"]), [{"tool": "demand_forecast", "days": days}], {}
        lines = [f"{i+1}. {f['name']} — ML 7-day forecast: ~{f['forecast_7d_units']} units (current stock: {f['current_stock']})" for i, f in enumerate(forecasts[:5])]
        return "7-Day ML Demand Forecast (predicted units):\n" + "\n".join(lines), [{"tool": "demand_forecast", "days": days}], {"demand_forecast": forecasts}

    # Default revenue/orders summary text answer
    if rev.get("total_orders", 0) == 0 and "today" in m:
        return (
            f"Today's revenue is ₹0.00 across 0 orders so far. Active products: {rev.get('active_products', 0)}, "
            f"low-stock SKUs: {rev.get('low_stock_products', 0)}.",
            tool_calls,
            datasets_used,
        )
    return (
        f"Revenue ({'today / last 24h' if days == 1 else f'last {days} days'}): ₹{rev.get('total_revenue', 0):,.2f} "
        f"across {rev.get('total_orders', 0)} orders ({rev.get('units_sold', 0)} units sold, AOV ₹{rev.get('average_order_value', 0):,.2f}). "
        f"{rev.get('low_stock_products', 0)} products are currently low on stock.",
        tool_calls,
        datasets_used,
    )


async def handle_dashboard_chat(
    db: Session,
    user_id: int,
    message: str,
    language: str = "en",
    conversation_id: Optional[int] = None,
    current_dashboard: Optional[DashboardSpec] = None,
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

    # Security: block prompt injection / SQL / secret extraction
    if _is_prompt_injection(message):
        reply = DOMAIN_REFUSAL.get(language, DOMAIN_REFUSAL["en"])
        db.add(AssistantMessage(conversation_id=conv.id, role="assistant", content=reply, language=language))
        db.commit()
        return {
            "conversation_id": conv.id,
            "reply": reply,
            "language": language,
            "mode": "security_guard",
            "intent": "OUT_OF_SCOPE",
            "domain_intent": "OUT_OF_SCOPE",
            "visualization_requested": False,
            "dashboard_spec": None,
            "datasets": {},
            "tool_calls": [],
        }

    # Security: require explicit confirmation before mutating prices/stock/campaigns
    if _is_mutation_request(message):
        reply = (
            "Action requires explicit confirmation: I operate in read-only analytics mode by default. "
            "To apply price changes, inventory adjustments, or publish campaigns, please confirm and use the dedicated Seller OS action controls."
        )
        db.add(AssistantMessage(conversation_id=conv.id, role="assistant", content=reply, language=language))
        db.commit()
        return {
            "conversation_id": conv.id,
            "reply": reply,
            "language": language,
            "mode": "confirmation_guard",
            "intent": "confirmation_required",
            "domain_intent": "TEXT_ANSWER",
            "visualization_requested": False,
            "dashboard_spec": None,
            "datasets": {},
            "tool_calls": [],
        }

    # Strict 4-Mode Backend Intent & Visualization Trigger
    req_analysis = analyze_copilot_request(message, has_active_visualization=current_dashboard is not None)
    domain_intent = req_analysis["intent"]
    visualization_requested = bool(req_analysis["visualization_requested"])
    requested_chart_type = req_analysis["requested_chart_type"]

    if domain_intent == "OUT_OF_SCOPE":
        refusal = DOMAIN_REFUSAL.get(language, DOMAIN_REFUSAL["en"])
        db.add(AssistantMessage(conversation_id=conv.id, role="assistant", content=refusal, language=language))
        db.commit()
        return {
            "conversation_id": conv.id,
            "reply": refusal,
            "language": language,
            "mode": "domain_guard_refusal",
            "intent": "OUT_OF_SCOPE",
            "domain_intent": "OUT_OF_SCOPE",
            "visualization_requested": False,
            "dashboard_spec": None,
            "datasets": {},
            "tool_calls": [],
        }

    if domain_intent == "AMBIGUOUS":
        clarify = CLARIFYING_PROMPT.get(language, CLARIFYING_PROMPT["en"])
        db.add(AssistantMessage(conversation_id=conv.id, role="assistant", content=clarify, language=language))
        db.commit()
        return {
            "conversation_id": conv.id,
            "reply": clarify,
            "language": language,
            "mode": "domain_guard_clarify",
            "intent": "AMBIGUOUS",
            "domain_intent": "AMBIGUOUS",
            "visualization_requested": False,
            "dashboard_spec": None,
            "datasets": {},
            "tool_calls": [],
        }

    if domain_intent == "STOCKMIND_HELP":
        help_text, _route = answer_stockmind_help(message, language)
        db.add(AssistantMessage(conversation_id=conv.id, role="assistant", content=help_text, language=language))
        db.commit()
        return {
            "conversation_id": conv.id,
            "reply": help_text,
            "language": language,
            "mode": "stockmind_help",
            "intent": "TEXT_ANSWER",
            "domain_intent": "STOCKMIND_HELP",
            "visualization_requested": False,
            "dashboard_spec": None,
            "datasets": {},
            "tool_calls": [],
        }

    # MODE A: TEXT_ANSWER (default — NEVER create or modify a dashboard!)
    if not visualization_requested:
        reply_text, tool_calls, datasets_used = await _answer_text_question(
            db=db,
            message=message,
            language=language,
            history=history,
            current_dashboard=current_dashboard,
            is_explain_only=req_analysis["is_explain_only"],
        )
        reply_text, provenance = validate_copilot_response(reply_text, tool_calls=tool_calls, datasets=datasets_used)
        assistant_msg = AssistantMessage(
            conversation_id=conv.id,
            role="assistant",
            content=reply_text,
            language=language,
            tool_calls_json=tool_calls,
            data_cards_json=[],
        )
        db.add(assistant_msg)
        db.commit()
        return {
            "conversation_id": conv.id,
            "message_id": assistant_msg.id,
            "reply": reply_text,
            "language": language,
            "mode": "text_answer",
            "intent": "TEXT_ANSWER",
            "domain_intent": "TEXT_ANSWER",
            "visualization_requested": False,
            "requested_chart_type": None,
            "provenance": provenance,
            "dashboard_spec": None,
            "datasets": {},
            "tool_calls": tool_calls,
        }

    # MODE B (VISUALIZATION_REQUEST) & MODE C (DASHBOARD_REQUEST)
    days = DATE_RANGE_TO_DAYS.get(_detect_date_range(message, "last_30_days"), 30)
    live_snapshot = {
        "revenue_summary": hydrate_data_source(db, "revenue_summary", days=days),
        "top_products": hydrate_data_source(db, "top_products", days=days, limit=5),
        "low_stock_alerts": hydrate_data_source(db, "inventory_alerts", limit=5),
        "demand_forecast": hydrate_data_source(db, "demand_forecast", limit=5),
    }

    spec: Optional[DashboardSpec] = None
    reply_text = ""
    mode = "grounded_dashboard_planner"

    patched = (
        _apply_followup_patch(current_dashboard, message, language)
        if (current_dashboard is not None and req_analysis["is_followup_edit"])
        else None
    )
    if patched is not None:
        spec, reply_text = patched
        mode = "context_patch"
    elif domain_intent == "VISUALIZATION_REQUEST":
        spec = _build_single_chart_spec(message, requested_chart_type, language)
        mode = "single_chart_builder"
    else:
        llm_out = await _call_groq_dashboard_planner(
            message=message,
            language=language,
            history=history,
            current_dashboard=current_dashboard,
            live_snapshot=live_snapshot,
        )
        if llm_out and isinstance(llm_out, dict) and llm_out.get("dashboard_spec"):
            try:
                spec = DashboardSpec.model_validate(llm_out["dashboard_spec"])
                reply_text = str(llm_out.get("reply") or "").strip()
                mode = "llm_dashboard_architect"
            except Exception as exc:
                logger.warning("LLM generated invalid dashboard spec, falling back: %s", exc)
                spec = None

        if spec is None:
            spec = _build_deterministic_spec(message, language)

    hydrated = hydrate_dashboard_spec(db, spec)
    datasets = hydrated["datasets"]
    insights, default_reply = _build_insights_and_reply(datasets, language, spec.title)
    if not spec.insights:
        spec = spec.model_copy(update={"insights": insights})
        hydrated["spec"] = spec.model_dump()
    if not reply_text:
        reply_text = default_reply

    tool_calls = [{"tool": ds_id, "days": DATE_RANGE_TO_DAYS.get(spec.filters.date_range, 30)} for ds_id in datasets.keys()]
    reply_text, provenance = validate_copilot_response(reply_text, tool_calls=tool_calls, datasets=datasets)

    assistant_msg = AssistantMessage(
        conversation_id=conv.id,
        role="assistant",
        content=reply_text,
        language=language,
        tool_calls_json=tool_calls,
        data_cards_json=[{"type": "dashboard_spec", "title": spec.title, "spec": hydrated["spec"]}],
    )
    db.add(assistant_msg)
    db.commit()

    return {
        "conversation_id": conv.id,
        "message_id": assistant_msg.id,
        "reply": reply_text,
        "language": language,
        "mode": mode,
        "intent": domain_intent,
        "domain_intent": domain_intent,
        "visualization_requested": True,
        "requested_chart_type": requested_chart_type,
        "provenance": provenance,
        "dashboard_spec": hydrated["spec"],
        "datasets": datasets,
        "tool_calls": tool_calls,
        "generated_at": hydrated["generated_at"],
    }
