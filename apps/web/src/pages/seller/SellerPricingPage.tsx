import React, { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Calculator,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Globe,
  HelpCircle,
  ImageOff,
  Plus,
  Search,
  SlidersHorizontal,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  TrendingUp,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { apiRequest, formatINR } from "@/services/api";

const FALLBACK_IMG =
  "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=200&q=80";

const FRIENDLY_ACTION_META: Record<
  string,
  { headline: string; badge: string; badgeCls: string; summary: (it: any) => string }
> = {
  consider_price_increase: {
    headline: "Consider Increasing This Product's Price",
    badge: "Increase Price",
    badgeCls: "bg-[#E6F7F5] text-[#16A394] border border-[#16A394]/30",
    summary: (it) =>
      `This product has shown strong sales (${it.sales_velocity} units sold) and healthy demand. You could test a small price increase while monitoring how many customers continue purchasing it.`,
  },
  avoid_discount_low_stock: {
    headline: "Avoid Discounts & Consider a Small Increase",
    badge: "Protect Margin",
    badgeCls: "bg-[#EFEFFD] text-[#6D5EF8] border border-[#6D5EF8]/30",
    summary: (it) =>
      `Stock is running low (${it.stock_quantity} left) while next-week predicted demand is ${it.forecast_demand} units. Avoid discounting and consider a modest price increase.`,
  },
  clearance_promotion: {
    headline: "Consider a Small Discount",
    badge: "Small Discount",
    badgeCls: "bg-amber-50 text-[#D97706] border border-amber-200",
    summary: (it) =>
      `You have extra stock (${it.stock_quantity} units) with slower past sales (${it.sales_velocity} units). A small discount can help move inventory without hurting your target margin.`,
  },
  maintain_and_fix_returns: {
    headline: "Keep Your Current Price (Review Returns)",
    badge: "Keep Price",
    badgeCls: "bg-amber-50 text-[#D97706] border border-amber-200",
    summary: () =>
      "Simulated return risk is elevated for this product. Keep the current price and focus on product description or sizing clarity rather than discounting.",
  },
  maintain_current_price: {
    headline: "Keep Your Current Price",
    badge: "Keep Price",
    badgeCls: "bg-[#F7F7F5] text-[#171717] border border-[#E5E7EB]",
    summary: () =>
      "Sales, stock, and profit margin are balanced right now. Maintaining your current selling price is recommended.",
  },
};

const MATCH_BADGE: Record<string, { label: string; cls: string }> = {
  exact_match: { label: "Exact Match", cls: "bg-[#E6F7F5] text-[#16A394]" },
  close_alternative: { label: "Close Alternative", cls: "bg-[#EFEFFD] text-[#6D5EF8]" },
  broadly_similar: { label: "Broadly Similar", cls: "bg-amber-50 text-[#D97706]" },
  not_comparable: { label: "Not Comparable", cls: "bg-red-50 text-[#DC2626]" },
};

export function SellerPricingPage() {
  const { t } = useTranslation();
  const qc = useQueryClient();

  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [showOverviewAdvanced, setShowOverviewAdvanced] = useState(false);

  // Competitor form state
  const [showAddComp, setShowAddComp] = useState(false);
  const [compMarketplace, setCompMarketplace] = useState("Amazon");
  const [compName, setCompName] = useState("");
  const [compUrl, setCompUrl] = useState("");
  const [compPrice, setCompPrice] = useState<string>("");
  const [compDelivery, setCompDelivery] = useState<string>("0");
  const [compBrand, setCompBrand] = useState("");
  const [compVariant, setCompVariant] = useState("");
  const [compSpecs, setCompSpecs] = useState("");
  const [compError, setCompError] = useState<string | null>(null);

  // Simulator inputs
  const [proposedPrice, setProposedPrice] = useState<number>(1499);
  const [discountPct, setDiscountPct] = useState<number>(0);
  const [expectedUnits, setExpectedUnits] = useState<number>(30);

  // Approval confirmation & messages
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [approvalMsg, setApprovalMsg] = useState<string | null>(null);
  const [approvalError, setApprovalError] = useState<string | null>(null);

  // Table expansion
  const [expandedRowId, setExpandedRowId] = useState<number | null>(null);
  const [showTableTech, setShowTableTech] = useState<Record<number, boolean>>({});

  const { data, isLoading } = useQuery<{ items: any[]; limitations_note: string }>({
    queryKey: ["seller-pricing"],
    queryFn: () => apiRequest("/seller/pricing/overview"),
  });

  const { data: history = [] } = useQuery<any[]>({
    queryKey: ["seller-pricing-history"],
    queryFn: () => apiRequest("/seller/pricing/history"),
  });

  const items = data?.items ?? [];

  const activeProd = useMemo(() => {
    if (!items.length) return null;
    return items.find((i) => i.product_id === selectedId) || items[0];
  }, [items, selectedId]);

  useEffect(() => {
    if (selectedId === null && items.length > 0) {
      setSelectedId(items[0].product_id);
      setProposedPrice(items[0].suggested_max_price || items[0].current_price);
      setDiscountPct(0);
    }
  }, [items, selectedId]);

  // Competitor data for active product
  const { data: compData, isFetching: loadingComp } = useQuery<any>({
    queryKey: ["seller-pricing-competitors", activeProd?.product_id],
    queryFn: () => apiRequest(`/seller/pricing/products/${activeProd.product_id}/competitors`),
    enabled: !!activeProd?.product_id,
  });

  // Free Competitor Discovery: Google Shopping link + Paste Competitor Product Link
  const [googleQuery, setGoogleQuery] = useState("");
  const [pastedUrl, setPastedUrl] = useState("");
  const [fallbackNeeded, setFallbackNeeded] = useState(false);
  const [inspectNotice, setInspectNotice] = useState<string | null>(null);
  const [extractedImageUrl, setExtractedImageUrl] = useState<string | null>(null);

  useEffect(() => {
    if (compData?.suggested_search_query) {
      setGoogleQuery(compData.suggested_search_query);
    }
  }, [compData?.suggested_search_query]);

  const inspectUrlMutation = useMutation({
    mutationFn: (url: string) =>
      apiRequest<any>(`/seller/pricing/products/${activeProd.product_id}/competitors/inspect-url`, {
        method: "POST",
        body: JSON.stringify({ product_url: url }),
      }),
    onSuccess: (res) => {
      setCompError(null);
      setCompUrl(res.product_url || pastedUrl);
      setCompMarketplace(res.marketplace_name || "Other");
      setCompName(res.title || "");
      setCompBrand(res.brand || "");
      setCompSpecs(res.specifications || "");
      setExtractedImageUrl(res.image_url || null);

      if (res.status === "ok" && res.listed_price) {
        // Auto-save extracted metadata listing
        addCompMutation.mutate({
          marketplace_name: res.marketplace_name || "Retailer",
          competitor_product_name: res.title || "Competitor Product",
          product_url: res.product_url,
          listed_price: res.listed_price,
          delivery_fee: 0,
          currency: res.currency || "INR",
          brand: res.brand || "",
          specifications: res.specifications || "",
          image_url: res.image_url || null,
          source_type: "url_metadata",
          match_classification: res.match_classification || "close_alternative",
          match_status: "proposed",
          match_reason: res.match_reason || "Extracted from product page metadata.",
        });
        setPastedUrl("");
        setFallbackNeeded(false);
        setInspectNotice(res.message);
      } else {
        setFallbackNeeded(true);
        setInspectNotice(res.message || "Enter the price manually below.");
      }
    },
    onError: (err: any) => {
      setInspectNotice(null);
      setCompError(err?.message || "Could not inspect that URL.");
      setFallbackNeeded(true);
      setCompUrl(pastedUrl);
    },
  });

  const addCompMutation = useMutation({
    mutationFn: (payload: any) =>
      apiRequest(`/seller/pricing/products/${activeProd.product_id}/competitors`, {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: () => {
      setCompError(null);
      setCompName("");
      setCompUrl("");
      setCompPrice("");
      setCompDelivery("0");
      setCompBrand("");
      setCompVariant("");
      setCompSpecs("");
      setShowAddComp(false);
      qc.invalidateQueries({ queryKey: ["seller-pricing-competitors", activeProd?.product_id] });
    },
    onError: (err: any) => setCompError(err?.message || "Failed to add competitor listing."),
  });

  const reviewMatchMutation = useMutation({
    mutationFn: ({ id, match_status }: { id: number; match_status: "confirmed" | "rejected" }) =>
      apiRequest(`/seller/pricing/competitors/${id}/match`, {
        method: "PATCH",
        body: JSON.stringify({ match_status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-pricing-competitors", activeProd?.product_id] }),
  });

  const deleteCompMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/seller/pricing/competitors/${id}`, { method: "DELETE" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-pricing-competitors", activeProd?.product_id] }),
  });

  const simMutation = useMutation({
    mutationFn: (payload: {
      cost_price: number | null;
      proposed_price: number;
      expected_units: number;
      discount_pct: number;
    }) =>
      apiRequest<any>("/seller/pricing/simulate", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });

  const approveMutation = useMutation({
    mutationFn: (payload: { product_id: number; new_price: number; reason: string }) =>
      apiRequest<any>("/seller/pricing/approve", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    onSuccess: (res) => {
      setConfirmOpen(false);
      setApprovalError(null);
      setApprovalMsg(`Price updated in PostgreSQL: ${formatINR(res.old_price)} → ${formatINR(res.new_price)}`);
      qc.invalidateQueries({ queryKey: ["seller-pricing"] });
      qc.invalidateQueries({ queryKey: ["seller-pricing-history"] });
      qc.invalidateQueries({ queryKey: ["seller-pricing-competitors", activeProd?.product_id] });
      qc.invalidateQueries({ queryKey: ["products"] });
    },
    onError: (err: any) => {
      setConfirmOpen(false);
      setApprovalError(err?.message || "Failed to update price.");
    },
  });

  const selectProduct = (prod: any, useSuggestedPrice = true) => {
    setSelectedId(prod.product_id);
    setProposedPrice(useSuggestedPrice ? prod.suggested_max_price || prod.current_price : prod.current_price);
    setDiscountPct(0);
    setSearchQuery("");
    setDropdownOpen(false);
    setApprovalMsg(null);
    setApprovalError(null);
    setCompError(null);
    simMutation.reset();
  };

  const filteredProducts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (p) =>
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        (p.category || "").toLowerCase().includes(q)
    );
  }, [items, searchQuery]);

  const handleSimInput = (setter: (v: number) => void, raw: string, min = 0, max?: number) => {
    const num = Number(raw);
    const safe = Number.isNaN(num) ? min : Math.max(min, max !== undefined ? Math.min(max, num) : num);
    setter(safe);
    if (simMutation.data || simMutation.error) {
      simMutation.reset();
    }
  };

  const sim = simMutation.data;
  const finalEffectivePreview = Math.round(proposedPrice * (1 - discountPct / 100) * 100) / 100;
  const actionMeta = activeProd
    ? FRIENDLY_ACTION_META[activeProd.recommended_action] || FRIENDLY_ACTION_META.maintain_current_price
    : FRIENDLY_ACTION_META.maintain_current_price;

  const marketSummary = compData?.market_summary;
  const combinedRec = compData?.combined_recommendation;
  const compListings: any[] = compData?.listings ?? [];

  const confirmationWarnings: string[] = [];
  if (activeProd) {
    if (!activeProd.cost_price) {
      confirmationWarnings.push("Unit cost is not recorded for this SKU, so profit margin cannot be verified.");
    } else if (finalEffectivePreview < activeProd.cost_price) {
      confirmationWarnings.push(
        `Warning: Final price (${formatINR(finalEffectivePreview)}) is below unit cost (${formatINR(
          activeProd.cost_price
        )}), resulting in a negative margin.`
      );
    } else if (((finalEffectivePreview - activeProd.cost_price) / finalEffectivePreview) * 100 < 20) {
      confirmationWarnings.push("Gross margin at this price is below 20%.");
    }
    if (activeProd.stock_quantity <= 10 && discountPct > 0) {
      confirmationWarnings.push(`Inventory is low (${activeProd.stock_quantity} left); discounting may cause a stockout.`);
    }
    if (combinedRec?.min_profitable_price && finalEffectivePreview < combinedRec.min_profitable_price) {
      confirmationWarnings.push(
        `Below minimum profitable floor (${formatINR(combinedRec.min_profitable_price)} at 25% target margin).`
      );
    }
  }

  return (
    <div className="space-y-6">
      {/* 1. Header */}
      <div>
        <div className="inline-flex items-center gap-1.5 rounded-full bg-[#EFEFFD] px-3 py-1 text-[11px] font-semibold text-[#6D5EF8] mb-2">
          <Sparkles className="h-3.5 w-3.5" />
          {t("poweredBySalesInventory")}
        </div>
        <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#171717]">
          {t("smartPriceAdvisorTitle")}
        </h1>
        <p className="text-sm text-[#6B7280] mt-1 max-w-2xl">{t("smartPriceAdvisorSubtitle")}</p>
        <p className="text-[11px] text-[#6B7280] mt-1">
          Pricing recommendations and profit simulations are estimates. Market comparisons use only verified seller-entered or authorized listings.
        </p>
      </div>

      {/* 2. Searchable Product Selector */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 space-y-2">
        <label className="block font-display text-sm font-bold text-[#171717]">
          {t("whichProductToPrice")}
        </label>
        <div className="relative">
          <div className="flex flex-wrap items-center gap-3 rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] p-2.5">
            {activeProd && (
              <img
                src={activeProd.image_url || FALLBACK_IMG}
                alt={activeProd.name}
                className="h-10 w-10 rounded-lg object-cover border border-[#E5E7EB] bg-white shrink-0"
              />
            )}
            <div className="flex-1 min-w-[200px] relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#6B7280]" />
              <input
                type="text"
                aria-label="Search product to price"
                value={searchQuery}
                onFocus={() => setDropdownOpen(true)}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setDropdownOpen(true);
                }}
                placeholder={
                  activeProd
                    ? `${activeProd.name} (${activeProd.sku}) — ${formatINR(activeProd.current_price)} • Search another...`
                    : "Search product by name or SKU..."
                }
                className="w-full rounded-lg border border-[#E5E7EB] bg-white py-2 pl-8 pr-3 text-xs font-medium outline-none focus:border-[#6D5EF8]"
              />
            </div>
            <button
              type="button"
              onClick={() => setDropdownOpen((o) => !o)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#E5E7EB] bg-white px-3 py-2 text-xs font-semibold text-[#171717] hover:border-[#6D5EF8]"
            >
              Select Product
              {dropdownOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
          </div>

          {dropdownOpen && (
            <div className="absolute z-30 mt-2 w-full max-h-72 overflow-y-auto rounded-2xl border border-[#E5E7EB] bg-white shadow-xl divide-y divide-[#E5E7EB]">
              {filteredProducts.length === 0 ? (
                <div className="p-4 text-xs text-[#6B7280]">No products match your search.</div>
              ) : (
                filteredProducts.map((p) => (
                  <button
                    key={p.product_id}
                    type="button"
                    onClick={() => selectProduct(p, true)}
                    className={`w-full flex items-center justify-between gap-3 px-4 py-2.5 text-left text-xs hover:bg-[#EFEFFD]/50 transition ${
                      activeProd?.product_id === p.product_id ? "bg-[#EFEFFD]/70" : ""
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <img
                        src={p.image_url || FALLBACK_IMG}
                        alt={p.name}
                        className="h-9 w-9 rounded-lg object-cover border border-[#E5E7EB] shrink-0"
                      />
                      <div className="min-w-0">
                        <div className="font-semibold text-[#171717] truncate">{p.name}</div>
                        <div className="text-[11px] text-[#6B7280]">{p.sku}</div>
                      </div>
                    </div>
                    <div className="shrink-0 text-right tabular-nums">
                      <div className="font-bold text-[#171717]">{formatINR(p.current_price)}</div>
                      <div className="text-[11px] text-[#6B7280]">{p.stock_quantity} in stock</div>
                    </div>
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-6 text-sm text-[#6B7280]">
          Loading product pricing intelligence...
        </div>
      ) : (
        activeProd && (
          <>
            {/* 3. Simple Product Overview */}
            <div className="space-y-3">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs text-[#6B7280]">Current Selling Price</div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#171717] tabular-nums">
                    {formatINR(activeProd.current_price)}
                  </div>
                </div>
                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs text-[#6B7280] inline-flex items-center gap-1">
                    Product Cost
                    <span title="What it costs you to source or make one unit.">
                      <HelpCircle className="h-3.5 w-3.5" />
                    </span>
                  </div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#171717] tabular-nums">
                    {activeProd.cost_price ? formatINR(activeProd.cost_price) : "Missing"}
                  </div>
                </div>
                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs text-[#6B7280] inline-flex items-center gap-1">
                    Units Sold Recently
                    <span title="Total units sold across recorded non-cancelled orders.">
                      <HelpCircle className="h-3.5 w-3.5" />
                    </span>
                  </div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#171717] tabular-nums">
                    {activeProd.sales_velocity} units
                  </div>
                </div>
                <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
                  <div className="text-xs text-[#6B7280]">Products Available in Stock</div>
                  <div className="mt-1 font-display text-2xl font-bold text-[#171717] tabular-nums">
                    {activeProd.stock_quantity} units
                  </div>
                </div>
              </div>

              <div>
                <button
                  type="button"
                  onClick={() => setShowOverviewAdvanced((v) => !v)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#6D5EF8] hover:underline"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  Advanced Details
                  {showOverviewAdvanced ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                </button>
                {showOverviewAdvanced && (
                  <div className="mt-2 grid grid-cols-1 sm:grid-cols-3 gap-3 rounded-2xl border border-[#E5E7EB] bg-white p-4 text-xs tabular-nums">
                    <div>
                      <span className="text-[#6B7280]">Current Gross Margin:</span>{" "}
                      <strong>
                        {activeProd.gross_margin_pct !== null ? `${activeProd.gross_margin_pct}%` : "Cost missing"}
                      </strong>
                    </div>
                    <div>
                      <span className="text-[#6B7280]">7-Day Demand Forecast (Prediction):</span>{" "}
                      <strong>~{activeProd.forecast_demand} units</strong>
                    </div>
                    <div>
                      <span className="text-[#6B7280]">Simulated Return Risk:</span>{" "}
                      <strong className="capitalize">{activeProd.return_risk_level}</strong>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* 4. Competitor Price Comparison ("How Much Are Similar Products Selling For?") */}
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-display text-lg font-bold text-[#171717] flex items-center gap-2">
                    <Globe className="h-5 w-5 text-[#6D5EF8]" />
                    How Much Are Similar Products Selling For?
                  </h2>
                  <p className="text-xs text-[#6B7280] mt-0.5">
                    Open Google Shopping in one click, copy a competitor product link, and paste it below.
                  </p>
                </div>
              </div>

              {/* 1. Free Automatic Google Search Link */}
              <div className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5]/70 p-4 space-y-3">
                <div className="text-xs font-bold text-[#171717]">
                  Step 1: Search Similar Products on Google Shopping (Free — No Paid API Needed)
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    aria-label="Google Shopping search query"
                    value={googleQuery}
                    onChange={(e) => setGoogleQuery(e.target.value)}
                    placeholder="Search query..."
                    className="flex-1 min-w-[220px] rounded-xl border border-[#E5E7EB] bg-white px-3.5 py-2 text-xs font-medium outline-none focus:border-[#6D5EF8]"
                  />
                  <a
                    href={`https://www.google.com/search?tbm=shop&q=${encodeURIComponent(
                      googleQuery || `${activeProd.name} India`
                    )}&gl=in`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#6D5EF8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
                  >
                    Open Google Shopping Results
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
              </div>

              {/* 2. Paste Competitor Product Link */}
              <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label htmlFor="paste-competitor-url" className="text-xs font-bold text-[#171717]">
                    Step 2: Paste Competitor Product Link
                  </label>
                  <button
                    type="button"
                    onClick={() => {
                      setShowAddComp((v) => !v);
                      setFallbackNeeded(false);
                      setCompError(null);
                    }}
                    className="text-[11px] font-semibold text-[#6D5EF8] hover:underline"
                  >
                    {showAddComp ? "Hide Manual Form" : "Or Add Manually"}
                  </button>
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (!pastedUrl.trim()) return;
                    setInspectNotice(null);
                    setCompError(null);
                    inspectUrlMutation.mutate(pastedUrl.trim());
                  }}
                  className="flex flex-wrap items-center gap-2"
                >
                  <input
                    id="paste-competitor-url"
                    type="url"
                    value={pastedUrl}
                    onChange={(e) => setPastedUrl(e.target.value)}
                    placeholder="Paste product link (e.g. https://www.amazon.in/dp/... or flipkart.com/...)"
                    className="flex-1 min-w-[240px] rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2 text-xs outline-none focus:border-[#6D5EF8] focus:bg-white"
                  />
                  <button
                    type="submit"
                    disabled={!pastedUrl.trim() || inspectUrlMutation.isPending || addCompMutation.isPending}
                    className="rounded-xl bg-[#171717] px-4 py-2 text-xs font-semibold text-white hover:bg-[#6D5EF8] disabled:opacity-50 transition"
                  >
                    {inspectUrlMutation.isPending ? "Checking Link..." : "Fetch & Match"}
                  </button>
                </form>

                {inspectNotice && <div className="text-xs text-[#6B7280]">{inspectNotice}</div>}
                {compError && <div className="text-xs font-medium text-[#DC2626]">{compError}</div>}

                {/* Simple manual price fallback when site blocks metadata or lacks price */}
                {fallbackNeeded && !showAddComp && (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      addCompMutation.mutate({
                        marketplace_name: compMarketplace || "Retailer",
                        competitor_product_name: compName || "Competitor Product",
                        product_url: compUrl || pastedUrl,
                        listed_price: Number(compPrice),
                        delivery_fee: Number(compDelivery || 0),
                        currency: "INR",
                        brand: compBrand,
                        specifications: compSpecs,
                        image_url: extractedImageUrl,
                        source_type: "manual",
                      });
                      setFallbackNeeded(false);
                      setPastedUrl("");
                    }}
                    className="rounded-xl border border-amber-200 bg-amber-50/50 p-3 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs"
                  >
                    <input
                      type="text"
                      required
                      value={compName}
                      onChange={(e) => setCompName(e.target.value)}
                      placeholder="Competitor Product Title"
                      className="rounded-lg border border-[#E5E7EB] bg-white px-3 py-1.5"
                    />
                    <input
                      type="number"
                      required
                      min={1}
                      step="0.01"
                      value={compPrice}
                      onChange={(e) => setCompPrice(e.target.value)}
                      placeholder="Listed Price (₹)"
                      className="rounded-lg border border-[#E5E7EB] bg-white px-3 py-1.5"
                    />
                    <button
                      type="submit"
                      className="rounded-lg bg-[#6D5EF8] px-3 py-1.5 font-semibold text-white hover:bg-[#5B4AE6]"
                    >
                      Save With Manual Price
                    </button>
                  </form>
                )}
              </div>

              {showAddComp && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    addCompMutation.mutate({
                      marketplace_name: compMarketplace,
                      competitor_product_name: compName,
                      product_url: compUrl,
                      listed_price: Number(compPrice),
                      delivery_fee: Number(compDelivery || 0),
                      currency: "INR",
                      brand: compBrand,
                      size_or_variant: compVariant,
                      specifications: compSpecs,
                    });
                  }}
                  className="rounded-2xl border border-[#6D5EF8]/25 bg-[#F7F7F5] p-4 space-y-3 text-xs"
                >
                  <div className="font-bold text-[#171717]">Add Verified Competitor Listing (Seller Entered)</div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                    <div>
                      <label className="block font-semibold mb-1">Marketplace</label>
                      <select
                        value={compMarketplace}
                        onChange={(e) => setCompMarketplace(e.target.value)}
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      >
                        <option value="Amazon">Amazon</option>
                        <option value="Flipkart">Flipkart</option>
                        <option value="Myntra">Myntra</option>
                        <option value="Ajio">Ajio</option>
                        <option value="Other">Other</option>
                      </select>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block font-semibold mb-1">Competitor Product Name *</label>
                      <input
                        type="text"
                        required
                        value={compName}
                        onChange={(e) => setCompName(e.target.value)}
                        placeholder="e.g. Fabindia Cotton Handloom Kurta"
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                    <div>
                      <label className="block font-semibold mb-1">Listed Price (₹) *</label>
                      <input
                        type="number"
                        required
                        min={1}
                        step="0.01"
                        value={compPrice}
                        onChange={(e) => setCompPrice(e.target.value)}
                        placeholder="1499"
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block font-semibold mb-1">Product URL (https://...) *</label>
                      <input
                        type="url"
                        required
                        value={compUrl}
                        onChange={(e) => setCompUrl(e.target.value)}
                        placeholder="https://www.amazon.in/dp/..."
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                    <div>
                      <label className="block font-semibold mb-1">Delivery Fee (₹)</label>
                      <input
                        type="number"
                        min={0}
                        step="0.01"
                        value={compDelivery}
                        onChange={(e) => setCompDelivery(e.target.value)}
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                    <div>
                      <label className="block font-semibold mb-1">Brand</label>
                      <input
                        type="text"
                        value={compBrand}
                        onChange={(e) => setCompBrand(e.target.value)}
                        placeholder="e.g. Fabindia"
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                    <div>
                      <label className="block font-semibold mb-1">Size / Variant</label>
                      <input
                        type="text"
                        value={compVariant}
                        onChange={(e) => setCompVariant(e.target.value)}
                        placeholder="e.g. M, Indigo"
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block font-semibold mb-1">Material & Specifications</label>
                      <input
                        type="text"
                        value={compSpecs}
                        onChange={(e) => setCompSpecs(e.target.value)}
                        placeholder="e.g. 100% handloom cotton, regular fit"
                        className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                      />
                    </div>
                  </div>
                  {compError && <div className="text-xs font-medium text-[#DC2626]">{compError}</div>}
                  <div className="flex items-center gap-2">
                    <button
                      type="submit"
                      disabled={addCompMutation.isPending}
                      className="rounded-xl bg-[#6D5EF8] px-4 py-2 font-semibold text-white hover:bg-[#5B4AE6] disabled:opacity-50"
                    >
                      {addCompMutation.isPending ? "Matching & Saving..." : "Save Competitor Listing"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowAddComp(false)}
                      className="rounded-xl border border-[#E5E7EB] bg-white px-4 py-2 font-semibold text-[#171717]"
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              )}

              {loadingComp ? (
                <div className="text-xs text-[#6B7280]">Loading competitor comparisons...</div>
              ) : compListings.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[#E5E7EB] bg-[#F7F7F5] p-5 text-xs text-[#6B7280]">
                  {compData?.live_provider_status?.message ||
                    "Live competitor prices are not available. Add verified competitor listings to compare."}
                </div>
              ) : (
                <div className="space-y-4">
                  {/* Market Price Summary */}
                  {marketSummary?.sufficient_data && (
                    <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs tabular-nums">
                      <div className="rounded-xl bg-[#F7F7F5] p-3 border border-[#E5E7EB]">
                        <div className="text-[#6B7280]">Lowest Comparable</div>
                        <div className="mt-1 font-bold text-base">{formatINR(marketSummary.lowest_price)}</div>
                      </div>
                      <div className="rounded-xl bg-[#EFEFFD]/60 p-3 border border-[#6D5EF8]/30">
                        <div className="text-[#6D5EF8] font-semibold">Market Median Price</div>
                        <div className="mt-1 font-bold text-base text-[#6D5EF8]">
                          {formatINR(marketSummary.median_price)}
                        </div>
                      </div>
                      <div className="rounded-xl bg-[#F7F7F5] p-3 border border-[#E5E7EB]">
                        <div className="text-[#6B7280]">Highest Comparable</div>
                        <div className="mt-1 font-bold text-base">{formatINR(marketSummary.highest_price)}</div>
                      </div>
                      <div className="rounded-xl bg-[#F7F7F5] p-3 border border-[#E5E7EB]">
                        <div className="text-[#6B7280]">Your Price vs Median</div>
                        <div className="mt-1 font-bold text-base">
                          {marketSummary.seller_diff_from_median >= 0 ? "+" : ""}
                          {formatINR(marketSummary.seller_diff_from_median)} ({marketSummary.seller_diff_pct}%)
                        </div>
                      </div>
                      <div className="rounded-xl bg-[#F7F7F5] p-3 border border-[#E5E7EB]">
                        <div className="text-[#6B7280]">Comparable Listings</div>
                        <div className="mt-1 font-bold text-base">
                          {marketSummary.comparable_count}
                          {marketSummary.has_stale_data && (
                            <span className="ml-1.5 text-[10px] font-semibold text-[#D97706]">(Has stale)</span>
                          )}
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Competitor Comparison Cards */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {compListings.map((c) => {
                      const mb = MATCH_BADGE[c.match_classification] || MATCH_BADGE.close_alternative;
                      return (
                        <div
                          key={c.id}
                          className={`rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5]/50 p-4 flex flex-col justify-between gap-3 text-xs ${
                            c.match_status === "rejected" ? "opacity-50" : ""
                          }`}
                        >
                          <div className="flex gap-3">
                            {c.image_url ? (
                              <img
                                src={c.image_url}
                                alt={c.competitor_product_name}
                                className="h-16 w-16 rounded-xl object-cover border border-[#E5E7EB] bg-white shrink-0"
                              />
                            ) : (
                              <div className="h-16 w-16 rounded-xl border border-[#E5E7EB] bg-white flex items-center justify-center text-[#6B7280] shrink-0">
                                <ImageOff className="h-5 w-5" />
                              </div>
                            )}
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span className="rounded bg-white border border-[#E5E7EB] px-1.5 py-0.5 text-[10px] font-bold">
                                  {c.marketplace_name}
                                </span>
                                <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${mb.cls}`}>
                                  {mb.label}
                                </span>
                                <span className="text-[10px] text-[#6B7280] capitalize">({c.match_status})</span>
                              </div>
                              <a
                                href={c.product_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="mt-1 font-semibold text-[#171717] hover:text-[#6D5EF8] inline-flex items-center gap-1 line-clamp-2"
                              >
                                {c.competitor_product_name}
                                <ExternalLink className="h-3 w-3 shrink-0" />
                              </a>
                              <p className="text-[11px] text-[#6B7280] mt-0.5 line-clamp-2">{c.match_reason}</p>
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#E5E7EB] tabular-nums">
                            <div>
                              <span className="font-bold text-sm text-[#171717]">{formatINR(c.effective_price)}</span>
                              {c.delivery_fee > 0 && (
                                <span className="ml-1 text-[10px] text-[#6B7280]">
                                  (+{formatINR(c.delivery_fee)} ship)
                                </span>
                              )}
                              <div className="text-[10px] text-[#6B7280]">
                                {c.source_type === "url_metadata"
                                  ? "Metadata Extracted"
                                  : c.source_type === "authorized_api"
                                  ? "API Verified"
                                  : "Seller Entered"}
                                {" • "}
                                {c.is_stale ? "Stale (>7d) • " : ""}
                                {new Date(c.last_verified_at).toLocaleDateString()}
                              </div>
                            </div>
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                title="Confirm comparable match"
                                onClick={() => reviewMatchMutation.mutate({ id: c.id, match_status: "confirmed" })}
                                className="rounded-lg border border-[#E5E7EB] bg-white p-1.5 text-[#16A394] hover:bg-[#E6F7F5]"
                              >
                                <ThumbsUp className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                title="Reject match"
                                onClick={() => reviewMatchMutation.mutate({ id: c.id, match_status: "rejected" })}
                                className="rounded-lg border border-[#E5E7EB] bg-white p-1.5 text-[#D97706] hover:bg-amber-50"
                              >
                                <ThumbsDown className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                title="Delete listing"
                                onClick={() => deleteCompMutation.mutate(c.id)}
                                className="rounded-lg border border-[#E5E7EB] bg-white p-1.5 text-[#DC2626] hover:bg-red-50"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* 5. Combined Pricing Recommendation Card */}
            <div className="rounded-3xl border border-[#6D5EF8]/30 bg-gradient-to-br from-[#F5F3FF] via-white to-[#E6F7F5] p-6 shadow-xs space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-[#6D5EF8] inline-flex items-center gap-1.5">
                  <TrendingUp className="h-4 w-4" />
                  StockMind Suggests — {activeProd.name} ({activeProd.sku})
                </span>
                <span className={`rounded-full px-3 py-0.5 text-[11px] font-semibold ${actionMeta.badgeCls}`}>
                  {combinedRec?.decision || actionMeta.badge} (Estimate)
                </span>
              </div>

              <h2 className="font-display text-2xl font-extrabold text-[#171717]">
                {combinedRec && combinedRec.decision !== "Insufficient Market Data"
                  ? combinedRec.decision
                  : actionMeta.headline}
              </h2>

              <div className="text-xs text-[#171717] space-y-1">
                <div>
                  Your product costs{" "}
                  <strong>{activeProd.cost_price ? formatINR(activeProd.cost_price) : "N/A (missing)"}</strong>. You
                  currently sell it for <strong>{formatINR(activeProd.current_price)}</strong>.
                  {marketSummary?.sufficient_data && (
                    <>
                      {" "}
                      Comparable listings have a median price of{" "}
                      <strong className="text-[#6D5EF8]">{formatINR(marketSummary.median_price)}</strong>.
                    </>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-6 text-sm tabular-nums pt-1">
                <div>
                  <span className="text-[#6B7280]">Current Price: </span>
                  <strong className="text-[#171717]">{formatINR(activeProd.current_price)}</strong>
                </div>
                <div>
                  <span className="text-[#6B7280]">Suggested Range: </span>
                  <strong className="text-[#6D5EF8]">
                    {formatINR(combinedRec?.suggested_min_price ?? activeProd.suggested_min_price)} –{" "}
                    {formatINR(combinedRec?.suggested_max_price ?? activeProd.suggested_max_price)}
                  </strong>
                </div>
                {combinedRec?.min_profitable_price && (
                  <div className="text-xs text-[#6B7280]">
                    Min Profitable Floor (25% margin): <strong>{formatINR(combinedRec.min_profitable_price)}</strong>
                  </div>
                )}
              </div>

              <p className="rounded-xl bg-white/90 border border-[#E5E7EB] px-4 py-3 text-xs text-[#171717] leading-relaxed">
                {combinedRec?.explanation || actionMeta.summary(activeProd)}
              </p>
            </div>

            {/* 6. Try a New Selling Price (Backend-Authoritative Simulator) */}
            <div className="rounded-2xl border border-[#E5E7EB] bg-white p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-display text-lg font-bold text-[#171717] flex items-center gap-2">
                    <Calculator className="h-5 w-5 text-[#6D5EF8]" />
                    {t("tryNewSellingPrice")} — {activeProd.name}
                  </h2>
                  <p className="text-xs text-[#6B7280] mt-0.5">
                    Test a price and discount before making any live store update.
                  </p>
                </div>
                <span className="rounded-full bg-[#EFEFFD] px-3 py-1 text-[11px] font-semibold text-[#6D5EF8]">
                  Outputs Are Estimates
                </span>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                <div>
                  <label htmlFor="new-selling-price" className="block font-bold text-[#171717] mb-1">
                    New Selling Price (₹)
                  </label>
                  <input
                    id="new-selling-price"
                    type="number"
                    min={1}
                    value={proposedPrice}
                    onChange={(e) => handleSimInput(setProposedPrice, e.target.value, 1)}
                    className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2.5 text-base font-bold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
                  />
                </div>
                <div>
                  <label htmlFor="discount-pct" className="block font-bold text-[#171717] mb-1">
                    Discount (%)
                  </label>
                  <input
                    id="discount-pct"
                    type="number"
                    min={0}
                    max={80}
                    value={discountPct}
                    onChange={(e) => handleSimInput(setDiscountPct, e.target.value, 0, 80)}
                    className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2.5 text-base font-bold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
                  />
                </div>
                <div>
                  <label htmlFor="expected-units-sold" className="block font-bold text-[#171717] mb-1">
                    Expected Units Sold <span className="font-normal text-[#6B7280]">(Your Assumption)</span>
                  </label>
                  <input
                    id="expected-units-sold"
                    type="number"
                    min={1}
                    value={expectedUnits}
                    onChange={(e) => handleSimInput(setExpectedUnits, e.target.value, 1)}
                    className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2.5 text-base font-bold tabular-nums outline-none focus:border-[#6D5EF8] focus:bg-white"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button
                  type="button"
                  disabled={simMutation.isPending}
                  onClick={() =>
                    simMutation.mutate({
                      cost_price: activeProd.cost_price,
                      proposed_price: proposedPrice,
                      expected_units: expectedUnits,
                      discount_pct: discountPct,
                    })
                  }
                  className="rounded-xl bg-[#171717] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#6D5EF8] transition disabled:opacity-50"
                >
                  {simMutation.isPending ? "Calculating..." : t("calculateEstimatedProfit")}
                </button>
                <button
                  type="button"
                  disabled={approveMutation.isPending || proposedPrice <= 0}
                  onClick={() => setConfirmOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#6D5EF8] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition disabled:opacity-50"
                >
                  <Check className="h-3.5 w-3.5" />
                  {t("applyNewPrice")}
                </button>
              </div>

              {sim && (
                <div className="space-y-4">
                  {sim.unit_gross_profit !== null && sim.unit_gross_profit < 0 && (
                    <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-[#DC2626] flex items-center gap-2">
                      <AlertTriangle className="h-4 w-4 shrink-0" />
                      Negative margin warning: Selling at {formatINR(sim.effective_price)} is below your product cost (
                      {formatINR(activeProd.cost_price)}).
                    </div>
                  )}

                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs tabular-nums">
                    <div className="rounded-xl bg-[#F7F7F5] p-3.5 border border-[#E5E7EB]">
                      <div className="text-[#6B7280]">Final Selling Price</div>
                      <div className="mt-1 font-bold text-base text-[#171717]">{formatINR(sim.effective_price)}</div>
                    </div>
                    <div className="rounded-xl bg-[#F7F7F5] p-3.5 border border-[#E5E7EB]">
                      <div className="text-[#6B7280]">vs Current Price</div>
                      <div className="mt-1 font-bold text-base">
                        {sim.effective_price - activeProd.current_price >= 0 ? "+" : ""}
                        {formatINR(sim.effective_price - activeProd.current_price)}
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#F7F7F5] p-3.5 border border-[#E5E7EB]">
                      <div className="text-[#6B7280]">Gross Profit / Unit</div>
                      <div className="mt-1 font-bold text-base">
                        {sim.unit_gross_profit !== null ? formatINR(sim.unit_gross_profit) : "Cost missing"}
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#F7F7F5] p-3.5 border border-[#E5E7EB]">
                      <div className="text-[#6B7280]">Est. Total Revenue</div>
                      <div className="mt-1 font-bold text-base">{formatINR(sim.scenario_revenue)}</div>
                    </div>
                    <div className="rounded-xl bg-[#F7F7F5] p-3.5 border border-[#E5E7EB]">
                      <div className="text-[#6B7280]">Est. Gross Profit</div>
                      <div className="mt-1 font-bold text-base text-[#6D5EF8]">
                        {sim.scenario_gross_profit !== null ? formatINR(sim.scenario_gross_profit) : "N/A"}
                      </div>
                    </div>
                    <div className="rounded-xl bg-[#F7F7F5] p-3.5 border border-[#E5E7EB]">
                      <div className="text-[#6B7280]">Profit Margin (Est.)</div>
                      <div className="mt-1 font-bold text-base text-[#16A394]">
                        {sim.gross_margin_pct !== null ? `${sim.gross_margin_pct}%` : "N/A"}
                      </div>
                    </div>
                  </div>

                  <p className="rounded-xl bg-[#EFEFFD]/50 border border-[#6D5EF8]/20 px-4 py-3 text-xs text-[#171717] leading-relaxed">
                    If you sell <strong>{expectedUnits}</strong> units at <strong>{formatINR(proposedPrice)}</strong>{" "}
                    each
                    {discountPct > 0
                      ? ` with a ${discountPct}% discount (${formatINR(sim.effective_price)} final)`
                      : " without a discount"}
                    , your estimated product revenue could be <strong>{formatINR(sim.scenario_revenue)}</strong>.
                    {activeProd.cost_price && sim.scenario_gross_profit !== null
                      ? ` With a unit cost of ${formatINR(activeProd.cost_price)}, your estimated gross profit before marketplace fees, shipping, and taxes would be ${formatINR(sim.scenario_gross_profit)}.`
                      : " Add a unit cost to see estimated gross profit (excluding fees, shipping, and taxes)."}
                  </p>
                </div>
              )}

              {approvalMsg && <div className="text-xs font-semibold text-[#16A394]">{approvalMsg}</div>}
              {approvalError && <div className="text-xs font-semibold text-[#DC2626]">{approvalError}</div>}
            </div>
          </>
        )
      )}

      {/* 7. Confirmation Dialog for Apply New Price */}
      {confirmOpen && activeProd && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="confirm-price-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
        >
          <div className="w-full max-w-md rounded-2xl border border-[#E5E7EB] bg-white p-6 shadow-2xl space-y-4">
            <h3 id="confirm-price-title" className="font-display text-lg font-bold text-[#171717]">
              Confirm New Selling Price
            </h3>
            <p className="text-xs text-[#6B7280]">
              This will update the live selling price in PostgreSQL and record an audit log entry.
            </p>
            <div className="rounded-xl bg-[#F7F7F5] p-4 space-y-1.5 text-xs tabular-nums">
              <div>
                <span className="text-[#6B7280]">Product:</span>{" "}
                <strong>
                  {activeProd.name} ({activeProd.sku})
                </strong>
              </div>
              <div>
                <span className="text-[#6B7280]">Current Selling Price:</span>{" "}
                <strong>{formatINR(activeProd.current_price)}</strong>
              </div>
              <div>
                <span className="text-[#6B7280]">New Selling Price:</span> <strong>{formatINR(proposedPrice)}</strong>
              </div>
              {discountPct > 0 && (
                <div>
                  <span className="text-[#6B7280]">Discount:</span> <strong>{discountPct}%</strong>
                </div>
              )}
              <div>
                <span className="text-[#6B7280]">Final Effective Price:</span>{" "}
                <strong className="text-[#6D5EF8]">{formatINR(finalEffectivePreview)}</strong>
              </div>
              {marketSummary?.sufficient_data && (
                <div>
                  <span className="text-[#6B7280]">Market Comparison Median:</span>{" "}
                  <strong>
                    {formatINR(marketSummary.median_price)} ({marketSummary.comparable_count} comparable listings)
                  </strong>
                </div>
              )}
            </div>

            {confirmationWarnings.length > 0 && (
              <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 space-y-1 text-xs text-[#D97706]">
                {confirmationWarnings.map((w, idx) => (
                  <div key={idx} className="flex items-start gap-2">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setConfirmOpen(false)}
                className="rounded-xl border border-[#E5E7EB] bg-white px-4 py-2 text-xs font-semibold text-[#171717]"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={approveMutation.isPending}
                onClick={() =>
                  approveMutation.mutate({
                    product_id: activeProd.product_id,
                    new_price: finalEffectivePreview,
                    reason: `Seller approved (${combinedRec?.decision || activeProd.recommended_action})`,
                  })
                }
                className="rounded-xl bg-[#6D5EF8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6] disabled:opacity-50"
              >
                {approveMutation.isPending ? "Updating..." : "Confirm & Update Price"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 8. Simplified Product Recommendations Table */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-hidden">
        <div className="border-b border-[#E5E7EB] px-5 py-4">
          <h2 className="font-display text-base font-bold text-[#171717]">All Store Products — Pricing Overview</h2>
          <p className="text-xs text-[#6B7280] mt-0.5">
            Review AI pricing suggestions or test a new selling price for any product
          </p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                <th className="p-3.5">Product</th>
                <th className="p-3.5 text-right">Current Price</th>
                <th className="p-3.5">Suggested Price</th>
                <th className="p-3.5">Recommendation</th>
                <th className="p-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {items.map((it) => {
                const meta = FRIENDLY_ACTION_META[it.recommended_action] || FRIENDLY_ACTION_META.maintain_current_price;
                const isExpanded = expandedRowId === it.product_id;
                const showTech = !!showTableTech[it.product_id];

                return (
                  <React.Fragment key={it.product_id}>
                    <tr className="hover:bg-[#F7F7F5]/70 transition">
                      <td className="p-3.5">
                        <div className="flex items-center gap-3">
                          <img
                            src={it.image_url || FALLBACK_IMG}
                            alt={it.name}
                            className="h-9 w-9 rounded-lg object-cover border border-[#E5E7EB] shrink-0"
                          />
                          <div>
                            <div className="font-semibold text-[#171717]">{it.name}</div>
                            <div className="text-[11px] text-[#6B7280]">{it.sku}</div>
                          </div>
                        </div>
                      </td>
                      <td className="p-3.5 text-right font-bold">{formatINR(it.current_price)}</td>
                      <td className="p-3.5 font-semibold text-[#6D5EF8]">
                        {formatINR(it.suggested_min_price)} – {formatINR(it.suggested_max_price)}
                      </td>
                      <td className="p-3.5">
                        <span className={`inline-block rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${meta.badgeCls}`}>
                          {meta.badge}
                        </span>
                      </td>
                      <td className="p-3.5 text-right space-x-3 whitespace-nowrap">
                        <button
                          type="button"
                          onClick={() => setExpandedRowId(isExpanded ? null : it.product_id)}
                          className="font-semibold text-[#6B7280] hover:text-[#171717]"
                        >
                          {isExpanded ? "Hide" : "Why?"}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            selectProduct(it, true);
                            window.scrollTo({ top: 0, behavior: "smooth" });
                          }}
                          className="font-semibold text-[#6D5EF8] hover:underline"
                        >
                          Try New Price
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr className="bg-[#F7F7F5]/80">
                        <td colSpan={5} className="px-4 py-3 text-xs text-[#171717] space-y-2">
                          <p className="leading-relaxed">{meta.summary(it)}</p>
                          <button
                            type="button"
                            onClick={() =>
                              setShowTableTech((prev) => ({ ...prev, [it.product_id]: !prev[it.product_id] }))
                            }
                            className="text-[11px] font-semibold text-[#6B7280] hover:text-[#6D5EF8]"
                          >
                            {showTech ? "Hide Advanced Details" : "Show Advanced Details"}
                          </button>
                          {showTech && (
                            <div className="rounded-xl border border-[#E5E7EB] bg-white p-3 text-[11px] text-[#6B7280] grid grid-cols-2 sm:grid-cols-5 gap-2">
                              <div>
                                Unit Cost: <strong>{it.cost_price ? formatINR(it.cost_price) : "Missing"}</strong>
                              </div>
                              <div>
                                Margin:{" "}
                                <strong>{it.gross_margin_pct !== null ? `${it.gross_margin_pct}%` : "N/A"}</strong>
                              </div>
                              <div>
                                Total Sold: <strong>{it.sales_velocity}</strong>
                              </div>
                              <div>
                                Stock: <strong>{it.stock_quantity}</strong>
                              </div>
                              <div>
                                7d Forecast: <strong>~{it.forecast_demand}</strong>
                              </div>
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
      </div>

      {/* Price Change Audit History */}
      {history.length > 0 && (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-sm font-bold mb-3">Approved Price Change Audit Log</h2>
          <div className="space-y-2 text-xs tabular-nums">
            {history.slice(0, 8).map((h) => (
              <div key={h.id} className="flex flex-wrap justify-between gap-2 border-b border-[#E5E7EB] pb-2">
                <span>
                  <strong>{h.product_name}</strong> ({h.sku}): {formatINR(h.old_price)} →{" "}
                  <strong className="text-[#6D5EF8]">{formatINR(h.new_price)}</strong> — {h.reason}
                </span>
                <span className="text-[#6B7280]">{new Date(h.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
