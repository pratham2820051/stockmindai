import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Activity,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FlaskConical,
  HelpCircle,
  PackageCheck,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { apiRequest } from "@/services/api";

const STATUS_META: Record<string, { label: string; cls: string; riskOrder: number }> = {
  stockout_risk: { label: "Running Out", cls: "bg-red-50 text-[#DC2626] border border-red-200", riskOrder: 0 },
  reorder_needed: { label: "Order More", cls: "bg-amber-50 text-[#D97706] border border-amber-200", riskOrder: 1 },
  overstock_risk: { label: "Extra Stock", cls: "bg-[#EFEFFD] text-[#6D5EF8] border border-[#6D5EF8]/30", riskOrder: 3 },
  healthy: { label: "Stock OK", cls: "bg-[#E6F7F5] text-[#16A394] border border-[#16A394]/30", riskOrder: 2 },
};

const FALLBACK_IMG =
  "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=200&q=80";

type PlannerMode = "live" | "simulator";
type TableSort = "reorder_desc" | "sales_desc" | "forecast_desc" | "stock_asc" | "risk_desc";

function sanitizeNonNegative(val: string): number {
  const num = Number(val);
  if (Number.isNaN(num) || num < 0) return 0;
  return Math.floor(num);
}

export function SellerRecommendationsPage() {
  const { t } = useTranslation();

  const [mode, setMode] = useState<PlannerMode>("live");
  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);
  const [productSearch, setProductSearch] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [showLiveAdvanced, setShowLiveAdvanced] = useState(false);

  // What-If Simulator State (hypothetical scenario: 120 / 45 / 10 -> 65)
  const [forecastDemand, setForecastDemand] = useState(120);
  const [currentStock, setCurrentStock] = useState(45);
  const [resellableReturns, setResellableReturns] = useState(10);
  const [showSimAdvanced, setShowSimAdvanced] = useState(false);
  const [safetyStock, setSafetyStock] = useState(0);
  const [inboundUnits, setInboundUnits] = useState(0);

  // Table state
  const [tableSort, setTableSort] = useState<TableSort>("reorder_desc");
  const [expandedRowId, setExpandedRowId] = useState<number | null>(null);
  const [showTechForRow, setShowTechForRow] = useState<Record<number, boolean>>({});

  // Load all-product live recommendations once
  const { data, isLoading } = useQuery<{ items: any[] }>({
    queryKey: ["seller-recommendations"],
    queryFn: () => apiRequest("/seller/inventory/recommendations"),
  });

  const allItems = data?.items ?? [];

  // Default selected product to first item once loaded
  useEffect(() => {
    if (selectedProductId === null && allItems.length > 0) {
      setSelectedProductId(allItems[0].product_id);
    }
  }, [allItems, selectedProductId]);

  // Read-only per-SKU fetch when a product is selected (does not retrain ML)
  const {
    data: selectedPlan,
    isFetching: loadingPlan,
    isError: planError,
  } = useQuery<any>({
    queryKey: ["seller-product-stock-plan", selectedProductId],
    queryFn: () => apiRequest(`/seller/inventory/recommendations/${selectedProductId}`),
    enabled: selectedProductId !== null && mode === "live",
  });

  const simMutation = useMutation({
    mutationFn: (payload: any) =>
      apiRequest<any>("/seller/inventory/simulate", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });

  const handleSimInput = (setter: (v: number) => void, raw: string) => {
    if (simMutation.data || simMutation.error) simMutation.reset();
    setter(sanitizeNonNegative(raw));
  };

  // Live product options filtered by search
  const filteredOptions = useMemo(() => {
    const q = productSearch.trim().toLowerCase();
    if (!q) return allItems;
    return allItems.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        (p.category || "").toLowerCase().includes(q)
    );
  }, [allItems, productSearch]);

  // Sorted recommendations table
  const sortedItems = useMemo(() => {
    const list = [...allItems];
    list.sort((a, b) => {
      switch (tableSort) {
        case "sales_desc":
          return (b.actual_sales_7d ?? 0) - (a.actual_sales_7d ?? 0);
        case "forecast_desc":
          return (b.forecast_demand ?? 0) - (a.forecast_demand ?? 0);
        case "stock_asc":
          return (a.current_stock ?? 0) - (b.current_stock ?? 0);
        case "risk_desc": {
          const ra = STATUS_META[a.status_flag]?.riskOrder ?? 9;
          const rb = STATUS_META[b.status_flag]?.riskOrder ?? 9;
          return ra !== rb ? ra - rb : (a.current_stock ?? 0) - (b.current_stock ?? 0);
        }
        case "reorder_desc":
        default:
          return (b.recommended_reorder ?? 0) - (a.recommended_reorder ?? 0);
      }
    });
    return list;
  }, [allItems, tableSort]);

  // What-If Simulator calculations
  const simWithoutReturns = Math.max(0, Math.ceil(forecastDemand + safetyStock - currentStock - inboundUnits));
  const simRecommended = Math.max(
    0,
    Math.ceil(forecastDemand + safetyStock - currentStock - inboundUnits - resellableReturns)
  );
  const simSaved = Math.max(0, simWithoutReturns - simRecommended);
  const simDisplay = simMutation.data || {
    reorder_without_returns: simWithoutReturns,
    recommended_reorder: simRecommended,
    units_saved_by_returns: simSaved,
  };

  const activeLiveSummary = selectedPlan || allItems.find((i) => i.product_id === selectedProductId) || null;
  const liveStatus = activeLiveSummary
    ? STATUS_META[activeLiveSummary.status_flag] || STATUS_META.healthy
    : STATUS_META.healthy;

  const formattedForecastTime = activeLiveSummary?.forecast_generated_at
    ? new Date(activeLiveSummary.forecast_generated_at).toLocaleString()
    : null;

  return (
    <div className="space-y-6">
      {/* Header + Mode Toggle */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-[#EFEFFD] px-3 py-1 text-[11px] font-semibold text-[#6D5EF8] mb-2">
            <Sparkles className="h-3.5 w-3.5" />
            {t("poweredByAiForecasting")}
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#171717]">
            {t("smartStockPlannerTitle")}
          </h1>
          <p className="text-sm text-[#6B7280] mt-1 max-w-2xl">{t("smartStockPlannerSubtitle")}</p>
        </div>

        {/* Live Product Data | What-If Simulator */}
        <div
          role="tablist"
          aria-label="Stock Planner Mode"
          className="inline-flex rounded-2xl border border-[#E5E7EB] bg-white p-1 shadow-xs"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === "live"}
            onClick={() => setMode("live")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
              mode === "live" ? "bg-[#6D5EF8] text-white" : "text-[#6B7280] hover:text-[#171717]"
            }`}
          >
            <PackageCheck className="h-3.5 w-3.5" />
            Live Product Data
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "simulator"}
            onClick={() => setMode("simulator")}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
              mode === "simulator" ? "bg-[#6D5EF8] text-white" : "text-[#6B7280] hover:text-[#171717]"
            }`}
          >
            <FlaskConical className="h-3.5 w-3.5" />
            What-If Simulator
          </button>
        </div>
      </div>

      {/* MODE 1: LIVE PRODUCT DATA */}
      {mode === "live" && (
        <div className="rounded-3xl border border-[#6D5EF8]/25 bg-gradient-to-br from-[#F5F3FF] via-white to-[#E6F7F5] p-6 shadow-xs space-y-6">
          {/* 1. Primary Product Selector */}
          <div className="space-y-2">
            <label className="block font-display text-base font-bold text-[#171717]">
              Which product do you want to plan stock for?
            </label>
            <div className="relative">
              <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-[#E5E7EB] bg-white p-3">
                {activeLiveSummary && (
                  <img
                    src={activeLiveSummary.image_url || FALLBACK_IMG}
                    alt={activeLiveSummary.name}
                    className="h-11 w-11 rounded-xl object-cover border border-[#E5E7EB] bg-[#F7F7F5] shrink-0"
                  />
                )}
                <div className="flex-1 min-w-[220px]">
                  <div className="relative">
                    <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#6B7280]" />
                    <input
                      type="text"
                      aria-label="Search product to plan stock"
                      value={productSearch}
                      onFocus={() => setDropdownOpen(true)}
                      onChange={(e) => {
                        setProductSearch(e.target.value);
                        setDropdownOpen(true);
                      }}
                      placeholder={
                        activeLiveSummary
                          ? `${activeLiveSummary.name} (${activeLiveSummary.sku}) — type to search another...`
                          : "Search product by name or SKU..."
                      }
                      className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] py-2 pl-8 pr-3 text-xs font-medium text-[#171717] outline-none focus:border-[#6D5EF8] focus:bg-white"
                    />
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => setDropdownOpen((o) => !o)}
                  className="inline-flex items-center gap-1 rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-2 text-xs font-semibold text-[#171717] hover:border-[#6D5EF8]"
                >
                  Choose Product
                  {dropdownOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
              </div>

              {dropdownOpen && (
                <div className="absolute z-30 mt-2 w-full max-h-72 overflow-y-auto rounded-2xl border border-[#E5E7EB] bg-white shadow-xl divide-y divide-[#E5E7EB]">
                  {filteredOptions.length === 0 ? (
                    <div className="p-4 text-xs text-[#6B7280]">No matching products found.</div>
                  ) : (
                    filteredOptions.map((item) => (
                      <button
                        key={item.product_id}
                        type="button"
                        onClick={() => {
                          setSelectedProductId(item.product_id);
                          setProductSearch("");
                          setDropdownOpen(false);
                        }}
                        className={`w-full flex items-center justify-between gap-3 px-4 py-2.5 text-left text-xs hover:bg-[#EFEFFD]/50 transition ${
                          selectedProductId === item.product_id ? "bg-[#EFEFFD]/70" : ""
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <img
                            src={item.image_url || FALLBACK_IMG}
                            alt={item.name}
                            className="h-9 w-9 rounded-lg object-cover border border-[#E5E7EB] shrink-0"
                          />
                          <div className="min-w-0">
                            <div className="font-semibold text-[#171717] truncate">{item.name}</div>
                            <div className="text-[11px] text-[#6B7280] truncate">
                              {item.sku}
                              {item.variants_summary ? ` • Sizes: ${item.variants_summary}` : ""}
                            </div>
                          </div>
                        </div>
                        <span className="shrink-0 rounded-full bg-[#F7F7F5] px-2.5 py-1 text-[11px] font-semibold text-[#171717] tabular-nums">
                          {item.current_stock} in stock
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          </div>

          {isLoading || loadingPlan ? (
            <div className="rounded-2xl bg-white p-6 text-xs text-[#6B7280]">
              Loading live inventory, sales, and ML forecast for this product...
            </div>
          ) : planError || !activeLiveSummary ? (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-5 text-xs text-[#DC2626]">
              Unable to load live stock data for this product. Please try selecting another SKU.
            </div>
          ) : (
            <>
              {/* 2. Actual Sales vs Predicted Sales (Visually Distinct KPI Cards) */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#171717]">
                      <Activity className="h-4 w-4 text-[#16A394]" />
                      Units Sold — Last 7 Days
                    </span>
                    <span className="rounded-full bg-[#E6F7F5] px-2.5 py-0.5 text-[10px] font-semibold text-[#16A394]">
                      Actual Orders
                    </span>
                  </div>
                  <div className="mt-2 font-display text-3xl font-extrabold text-[#171717] tabular-nums">
                    {activeLiveSummary.actual_sales_7d ?? 0} units
                  </div>
                  <p className="mt-1 text-xs text-[#6B7280]">
                    Actual units purchased by customers in qualifying orders over the last 7 days.
                  </p>
                </div>

                <div className="rounded-2xl border border-[#6D5EF8]/30 bg-white p-5">
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#6D5EF8]">
                      <TrendingUp className="h-4 w-4 text-[#6D5EF8]" />
                      Expected Sales — Next 7 Days
                    </span>
                    <span className="rounded-full bg-[#EFEFFD] px-2.5 py-0.5 text-[10px] font-semibold text-[#6D5EF8]">
                      ML Forecast (Prediction)
                    </span>
                  </div>
                  {activeLiveSummary.forecast_available === false ? (
                    <div className="mt-2">
                      <div className="font-display text-xl font-bold text-[#D97706]">Forecast unavailable</div>
                      <p className="mt-1 text-xs text-[#6B7280]">
                        No forecast run found yet. Run the forecast pipeline on the Demand Forecasting page.
                      </p>
                    </div>
                  ) : (
                    <>
                      <div className="mt-2 font-display text-3xl font-extrabold text-[#6D5EF8] tabular-nums">
                        ~{activeLiveSummary.forecast_demand} units
                      </div>
                      <p className="mt-1 text-xs text-[#6B7280]">
                        Predicted demand (not guaranteed sales)
                        {formattedForecastTime ? ` • Generated ${formattedForecastTime}` : ""}.
                      </p>
                    </>
                  )}
                </div>
              </div>

              {/* 3. Live Stock & Return Inputs (Auto-filled from PostgreSQL) */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs font-semibold text-[#6B7280]">Products Already in Stock</div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#171717] tabular-nums">
                    {activeLiveSummary.current_stock} units
                  </div>
                  <div className="text-[11px] text-[#6B7280] mt-0.5">Live sellable inventory in your shop</div>
                </div>

                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs font-semibold text-[#6B7280]">Returned Products You Can Sell Again</div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#16A394] tabular-nums">
                    {activeLiveSummary.expected_resellable_returns} units
                  </div>
                  <div className="text-[11px] text-[#6B7280] mt-0.5">
                    {activeLiveSummary.expected_resellable_returns > 0
                      ? `Inspected resellable returns arriving within ${activeLiveSummary.lead_time_days}d lead time`
                      : "No pending resellable returns within supplier lead time"}
                  </div>
                </div>

                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs font-semibold text-[#6B7280]">Supplier Lead Time</div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#171717] tabular-nums">
                    {activeLiveSummary.lead_time_days} days
                  </div>
                  <div className="text-[11px] text-[#6B7280] mt-0.5">Configured restock delivery window</div>
                </div>
              </div>

              {/* Collapsible Advanced Settings (Read-only store config) */}
              <div>
                <button
                  type="button"
                  onClick={() => setShowLiveAdvanced((v) => !v)}
                  className="inline-flex items-center gap-2 text-xs font-semibold text-[#6D5EF8] hover:underline"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  {t("advancedSettings")} (Safety Stock & Incoming Supply)
                  {showLiveAdvanced ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
                {showLiveAdvanced && (
                  <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-2xl border border-[#E5E7EB] bg-white/90 p-4 text-xs">
                    <div>
                      <div className="font-bold text-[#171717]">Extra Buffer Stock (Safety Stock)</div>
                      <div className="mt-1 text-base font-bold tabular-nums">{activeLiveSummary.safety_stock} units</div>
                      <p className="text-[11px] text-[#6B7280]">Configured buffer for unexpected demand spikes.</p>
                    </div>
                    <div>
                      <div className="font-bold text-[#171717]">Incoming Supply (Inbound Units)</div>
                      <div className="mt-1 text-base font-bold tabular-nums">{activeLiveSummary.inbound_units} units</div>
                      <p className="text-[11px] text-[#6B7280]">
                        {activeLiveSummary.inbound_units > 0
                          ? "Units already on the way from your supplier."
                          : "No incoming supplier shipments currently recorded for this SKU."}
                      </p>
                    </div>
                  </div>
                )}
              </div>

              {/* 4. Big Recommendation Output for Selected Product */}
              <div className="rounded-2xl border border-[#6D5EF8]/30 bg-white p-6 shadow-sm space-y-4">
                <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-bold uppercase tracking-wider text-[#6D5EF8]">
                        Product: {activeLiveSummary.name} ({activeLiveSummary.sku})
                      </span>
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${liveStatus.cls}`}>
                        {liveStatus.label}
                      </span>
                    </div>
                    <div className="mt-2 font-display text-3xl sm:text-4xl font-extrabold text-[#171717] tabular-nums">
                      StockMind Recommends: Order {activeLiveSummary.recommended_reorder} New Units
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[#6B7280] tabular-nums">
                      <span>
                        Reorder without returns:{" "}
                        <strong className="text-[#171717]">{activeLiveSummary.reorder_without_returns} units</strong>
                      </span>
                      <span>•</span>
                      <span>
                        With StockMind:{" "}
                        <strong className="text-[#6D5EF8]">{activeLiveSummary.recommended_reorder} units</strong>
                      </span>
                    </div>
                  </div>

                  <div className="rounded-2xl border border-[#16A394]/30 bg-[#E6F7F5] px-5 py-4 shrink-0">
                    <div className="flex items-center gap-2 text-xs font-semibold text-[#16A394]">
                      <ShieldCheck className="h-4 w-4" />
                      Estimated Purchasing Avoided
                    </div>
                    <div className="mt-1 font-display text-lg font-bold text-[#171717] tabular-nums">
                      {activeLiveSummary.units_saved_by_returns} extra units
                    </div>
                  </div>
                </div>

                <div className="rounded-xl bg-[#F7F7F5] p-4 space-y-1.5">
                  <div className="text-xs font-bold text-[#171717]">How was this calculated?</div>
                  <p className="text-xs text-[#171717] leading-relaxed">
                    Based on <strong>{activeLiveSummary.name}</strong>'s predicted next-week sales (
                    {activeLiveSummary.forecast_available === false
                      ? "forecast unavailable, treated as 0"
                      : `${activeLiveSummary.forecast_demand} units`}
                    ), safety buffer ({activeLiveSummary.safety_stock} units), current stock (
                    {activeLiveSummary.current_stock} units), incoming supply ({activeLiveSummary.inbound_units} units),
                    and eligible returned inventory ({activeLiveSummary.expected_resellable_returns} units), StockMind
                    recommends ordering <strong>{activeLiveSummary.recommended_reorder} new units</strong>. (Last 7 days
                    actual sales: {activeLiveSummary.actual_sales_7d ?? 0} units.)
                  </p>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* MODE 2: WHAT-IF SIMULATOR (HYPOTHETICAL SCENARIOS) */}
      {mode === "simulator" && (
        <div className="rounded-3xl border border-[#6D5EF8]/25 bg-gradient-to-br from-[#F5F3FF] via-white to-[#E6F7F5] p-6 shadow-xs space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-bold text-[#171717] flex items-center gap-2">
              <FlaskConical className="h-5 w-5 text-[#6D5EF8]" />
              {t("howMuchStockTitle")}
            </h2>
            <span className="rounded-full bg-amber-50 border border-amber-200 px-3 py-1 text-[11px] font-semibold text-[#D97706]">
              Hypothetical Scenario — Not Live Store Data
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
              <label htmlFor="expected-sales-input" className="block text-sm font-bold text-[#171717]">
                {t("expectedSalesLabel")}
              </label>
              <p className="text-xs text-[#6B7280] mt-0.5 mb-3">{t("expectedSalesDesc")}</p>
              <input
                id="expected-sales-input"
                type="number"
                min={0}
                value={forecastDemand}
                onChange={(e) => handleSimInput(setForecastDemand, e.target.value)}
                className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2.5 text-lg font-bold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
              />
            </div>

            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
              <label htmlFor="in-stock-input" className="block text-sm font-bold text-[#171717]">
                {t("inStockLabel")}
              </label>
              <p className="text-xs text-[#6B7280] mt-0.5 mb-3">{t("inStockDesc")}</p>
              <input
                id="in-stock-input"
                type="number"
                min={0}
                value={currentStock}
                onChange={(e) => handleSimInput(setCurrentStock, e.target.value)}
                className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2.5 text-lg font-bold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
              />
            </div>

            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
              <label htmlFor="returned-resell-input" className="block text-sm font-bold text-[#171717]">
                {t("returnedResellLabel")}
              </label>
              <p className="text-xs text-[#6B7280] mt-0.5 mb-3">{t("returnedResellDesc")}</p>
              <input
                id="returned-resell-input"
                type="number"
                min={0}
                value={resellableReturns}
                onChange={(e) => handleSimInput(setResellableReturns, e.target.value)}
                className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2.5 text-lg font-bold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
              />
            </div>
          </div>

          <div>
            <button
              type="button"
              onClick={() => setShowSimAdvanced((v) => !v)}
              className="inline-flex items-center gap-2 text-xs font-semibold text-[#6D5EF8] hover:underline"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              {t("advancedSettings")}
              {showSimAdvanced ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>

            {showSimAdvanced && (
              <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-4 rounded-2xl border border-[#E5E7EB] bg-white/90 p-4">
                <div>
                  <label htmlFor="safety-stock-input" className="inline-flex items-center gap-1.5 text-xs font-bold">
                    Extra Buffer Stock (Safety Stock)
                    <span title="Extra backup units you want to keep in case sales spike unexpectedly.">
                      <HelpCircle className="h-3.5 w-3.5 text-[#6B7280]" />
                    </span>
                  </label>
                  <input
                    id="safety-stock-input"
                    type="number"
                    min={0}
                    value={safetyStock}
                    onChange={(e) => handleSimInput(setSafetyStock, e.target.value)}
                    className="mt-2 w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-2 text-sm font-semibold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
                  />
                </div>
                <div>
                  <label htmlFor="inbound-units-input" className="inline-flex items-center gap-1.5 text-xs font-bold">
                    Stock Already on the Way (Inbound)
                    <span title="Units already shipped from suppliers.">
                      <HelpCircle className="h-3.5 w-3.5 text-[#6B7280]" />
                    </span>
                  </label>
                  <input
                    id="inbound-units-input"
                    type="number"
                    min={0}
                    value={inboundUnits}
                    onChange={(e) => handleSimInput(setInboundUnits, e.target.value)}
                    className="mt-2 w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-2 text-sm font-semibold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
                  />
                </div>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-[#6D5EF8]/30 bg-white p-6 shadow-sm space-y-4">
            <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
              <div>
                <div className="text-xs font-bold uppercase tracking-wider text-[#6D5EF8]">
                  {t("stockMindRecommends")} (Hypothetical)
                </div>
                <div className="mt-1 font-display text-3xl sm:text-4xl font-extrabold text-[#171717] tabular-nums">
                  Order {simDisplay.recommended_reorder} New Units
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-4 text-xs text-[#6B7280] tabular-nums">
                  <span>
                    Without considering returns:{" "}
                    <strong className="text-[#171717]">{simDisplay.reorder_without_returns} units</strong>
                  </span>
                  <span>•</span>
                  <span>
                    With StockMind:{" "}
                    <strong className="text-[#6D5EF8]">{simDisplay.recommended_reorder} units</strong>
                  </span>
                </div>
              </div>
              <div className="rounded-2xl border border-[#16A394]/30 bg-[#E6F7F5] px-5 py-4 shrink-0">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#16A394]">
                  <ShieldCheck className="h-4 w-4" />
                  Estimated Purchasing Avoided
                </div>
                <div className="mt-1 font-display text-lg font-bold text-[#171717] tabular-nums">
                  {simDisplay.units_saved_by_returns} extra units
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                disabled={simMutation.isPending}
                onClick={() =>
                  simMutation.mutate({
                    forecast_demand: forecastDemand,
                    current_stock: currentStock,
                    safety_stock: safetyStock,
                    lead_time_days: 7,
                    inbound_units: inboundUnits,
                    expected_resellable_returns: resellableReturns,
                  })
                }
                className="rounded-xl bg-[#6D5EF8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition disabled:opacity-50"
              >
                {simMutation.isPending ? "Checking..." : t("checkMyCalc")}
              </button>
              {simMutation.isSuccess && (
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[#16A394]">
                  <CheckCircle2 className="h-4 w-4" />
                  Verified with StockMind backend: Order {simMutation.data.recommended_reorder} new units.
                </span>
              )}
              {simMutation.isError && (
                <span className="text-xs font-medium text-[#DC2626]">
                  Could not verify: {(simMutation.error as Error)?.message || "Please try again."}
                </span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ALL-PRODUCT LIVE RECOMMENDATIONS TABLE */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-hidden">
        <div className="border-b border-[#E5E7EB] px-5 py-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-base font-bold text-[#171717]">
              All Products — Live Stock Recommendations
            </h2>
            <p className="text-xs text-[#6B7280] mt-0.5">
              Click any product row to load it into the Smart Stock Planner above
            </p>
          </div>
          <select
            aria-label="Sort product recommendations"
            value={tableSort}
            onChange={(e) => setTableSort(e.target.value as TableSort)}
            className="rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-1.5 text-xs font-medium outline-none focus:border-[#6D5EF8]"
          >
            <option value="reorder_desc">Sort: Largest Recommended Order</option>
            <option value="sales_desc">Sort: Highest Sales (Last 7d)</option>
            <option value="forecast_desc">Sort: Highest Predicted Demand</option>
            <option value="stock_asc">Sort: Lowest Stock</option>
            <option value="risk_desc">Sort: Highest Stockout Risk</option>
          </select>
        </div>

        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Checking your products and forecasts...</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                  <th className="p-3.5">Product Name</th>
                  <th className="p-3.5 text-right">Units Sold (Last 7d)</th>
                  <th className="p-3.5 text-right">Expected Sales (Next 7d)</th>
                  <th className="p-3.5 text-right">Available Stock</th>
                  <th className="p-3.5 text-right">Recommended New Order</th>
                  <th className="p-3.5">Stock Status</th>
                  <th className="p-3.5 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
                {sortedItems.map((r) => {
                  const statusInfo = STATUS_META[r.status_flag] || STATUS_META.healthy;
                  const isSelected = mode === "live" && selectedProductId === r.product_id;
                  const isExpanded = expandedRowId === r.product_id;
                  const showTech = !!showTechForRow[r.product_id];

                  return (
                    <React.Fragment key={r.product_id}>
                      <tr
                        onClick={() => {
                          setMode("live");
                          setSelectedProductId(r.product_id);
                          window.scrollTo({ top: 0, behavior: "smooth" });
                        }}
                        className={`cursor-pointer transition ${
                          isSelected ? "bg-[#EFEFFD]/50" : "hover:bg-[#F7F7F5]/70"
                        }`}
                      >
                        <td className="p-3.5">
                          <div className="flex items-center gap-3">
                            <img
                              src={r.image_url || FALLBACK_IMG}
                              alt={r.name}
                              className="h-9 w-9 rounded-lg object-cover border border-[#E5E7EB] shrink-0"
                            />
                            <div>
                              <div className="font-semibold text-[#171717]">{r.name}</div>
                              <div className="text-[11px] text-[#6B7280]">{r.sku}</div>
                            </div>
                          </div>
                        </td>
                        <td className="p-3.5 text-right font-medium">{r.actual_sales_7d ?? 0}</td>
                        <td className="p-3.5 text-right text-[#6D5EF8] font-medium">~{r.forecast_demand}</td>
                        <td className="p-3.5 text-right font-semibold">{r.current_stock}</td>
                        <td className="p-3.5 text-right">
                          <span
                            className={`inline-block rounded-lg px-2.5 py-1 font-bold ${
                              r.recommended_reorder > 0 ? "bg-[#EFEFFD] text-[#6D5EF8]" : "text-[#6B7280]"
                            }`}
                          >
                            {r.recommended_reorder > 0 ? `+${r.recommended_reorder} units` : "0"}
                          </span>
                        </td>
                        <td className="p-3.5">
                          <span className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${statusInfo.cls}`}>
                            {statusInfo.label}
                          </span>
                        </td>
                        <td className="p-3.5 text-right" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            onClick={() => setExpandedRowId(isExpanded ? null : r.product_id)}
                            className="text-xs font-semibold text-[#6D5EF8] hover:underline"
                          >
                            {isExpanded ? "Hide" : "Why?"}
                          </button>
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr className="bg-[#F7F7F5]/80">
                          <td colSpan={7} className="px-4 py-3 text-xs text-[#171717] space-y-2">
                            <p className="leading-relaxed">
                              Actual sales (last 7d): {r.actual_sales_7d ?? 0} units. Predicted next-week sales: ~
                              {r.forecast_demand} units. Available stock: {r.current_stock} units
                              {r.expected_resellable_returns > 0
                                ? `, plus ${r.expected_resellable_returns} eligible resellable returns`
                                : ""}
                              . Recommended new order: {r.recommended_reorder} units.
                            </p>
                            <button
                              type="button"
                              onClick={() =>
                                setShowTechForRow((prev) => ({ ...prev, [r.product_id]: !prev[r.product_id] }))
                              }
                              className="text-[11px] font-semibold text-[#6B7280] hover:text-[#6D5EF8]"
                            >
                              {showTech ? "Hide technical details" : "Show technical details"}
                            </button>
                            {showTech && (
                              <div className="rounded-xl border border-[#E5E7EB] bg-white p-3 text-[11px] text-[#6B7280]">
                                {r.explanation} (Safety stock: {r.safety_stock}, Inbound: {r.inbound_units}, Without
                                returns: {r.reorder_without_returns}, Saved: {r.units_saved_by_returns})
                              </div>
                            )}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
