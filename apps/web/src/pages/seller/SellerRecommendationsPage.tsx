import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Calculator, Sparkles } from "lucide-react";
import { apiRequest } from "@/services/api";

export function SellerRecommendationsPage() {
  const { data, isLoading } = useQuery<{ items: any[] }>({
    queryKey: ["seller-recommendations"],
    queryFn: () => apiRequest("/seller/inventory/recommendations"),
  });

  // What-If Simulator State (defaults to illustrative scenario from spec: 120 demand, 45 stock, 10 returns -> 65)
  const [forecastDemand, setForecastDemand] = useState(120);
  const [currentStock, setCurrentStock] = useState(45);
  const [safetyStock, setSafetyStock] = useState(0);
  const [inboundUnits, setInboundUnits] = useState(0);
  const [resellableReturns, setResellableReturns] = useState(10);

  const simMutation = useMutation({
    mutationFn: (payload: any) =>
      apiRequest<any>("/seller/inventory/simulate", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
  });

  const simResult = simMutation.data || {
    reorder_without_returns: Math.max(0, Math.ceil(forecastDemand + safetyStock - currentStock - inboundUnits)),
    recommended_reorder: Math.max(
      0,
      Math.ceil(forecastDemand + safetyStock - currentStock - inboundUnits - resellableReturns)
    ),
    units_saved_by_returns: Math.max(
      0,
      Math.max(0, Math.ceil(forecastDemand + safetyStock - currentStock - inboundUnits)) -
        Math.max(0, Math.ceil(forecastDemand + safetyStock - currentStock - inboundUnits - resellableReturns))
    ),
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <Sparkles className="h-6 w-6 text-[#6D5EF8]" />
          Smart Return-Aware Inventory Optimization
        </h1>
        <p className="text-xs text-[#6B7280] mt-1">
          Connects 7-day demand forecasts, current sellable stock, and timely resellable returns to prevent over-ordering.
        </p>
      </div>

      {/* Interactive What-If Simulator */}
      <div className="rounded-2xl border border-[#6D5EF8]/30 bg-gradient-to-br from-[#EFEFFD]/60 to-[#E6F7F5]/60 p-6">
        <div className="flex items-center justify-between flex-wrap gap-2 mb-4">
          <h2 className="font-display text-base font-bold flex items-center gap-2">
            <Calculator className="h-4 w-4 text-[#6D5EF8]" /> What-If Replenishment Simulator
          </h2>
          <span className="rounded-full bg-white px-3 py-0.5 text-[11px] font-semibold text-[#6D5EF8]">
            Illustrative / Interactive Scenario
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <div>
            <label className="block font-semibold mb-1">Forecast Demand</label>
            <input
              type="number"
              value={forecastDemand}
              onChange={(e) => setForecastDemand(Number(e.target.value))}
              className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Available Stock</label>
            <input
              type="number"
              value={currentStock}
              onChange={(e) => setCurrentStock(Number(e.target.value))}
              className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Safety Stock</label>
            <input
              type="number"
              value={safetyStock}
              onChange={(e) => setSafetyStock(Number(e.target.value))}
              className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Inbound Units</label>
            <input
              type="number"
              value={inboundUnits}
              onChange={(e) => setInboundUnits(Number(e.target.value))}
              className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
            />
          </div>
          <div>
            <label className="block font-semibold mb-1">Resellable Returns</label>
            <input
              type="number"
              value={resellableReturns}
              onChange={(e) => setResellableReturns(Number(e.target.value))}
              className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
            />
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="rounded-xl bg-white p-4 border border-[#E5E7EB]">
            <div className="text-xs text-[#6B7280]">Reorder Without Returns</div>
            <div className="mt-1 font-display text-2xl font-bold tabular-nums">
              {simResult.reorder_without_returns} units
            </div>
          </div>
          <div className="rounded-xl bg-white p-4 border border-[#6D5EF8]">
            <div className="text-xs font-semibold text-[#6D5EF8]">Return-Aware Recommended Reorder</div>
            <div className="mt-1 font-display text-2xl font-bold text-[#6D5EF8] tabular-nums">
              {simResult.recommended_reorder} units
            </div>
          </div>
          <div className="rounded-xl bg-white p-4 border border-[#16A394]">
            <div className="text-xs font-semibold text-[#16A394]">Overstock Avoided</div>
            <div className="mt-1 font-display text-2xl font-bold text-[#16A394] tabular-nums">
              {simResult.units_saved_by_returns} units saved
            </div>
          </div>
        </div>

        <button
          type="button"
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
          className="mt-4 rounded-xl bg-[#6D5EF8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
        >
          Verify Calculation via Backend API
        </button>
      </div>

      {/* Live SKU Recommendations Table */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Computing return-aware recommendations...</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                <th className="p-3">Product</th>
                <th className="p-3 text-right">Stock</th>
                <th className="p-3 text-right">7d Forecast</th>
                <th className="p-3 text-right">Safety</th>
                <th className="p-3 text-right">Resellable Returns</th>
                <th className="p-3 text-right">Without Returns</th>
                <th className="p-3 text-right">Return-Aware Reorder</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {(data?.items ?? []).map((r) => (
                <tr key={r.product_id}>
                  <td className="p-3">
                    <div className="font-semibold">{r.name}</div>
                    <div className="text-[11px] text-[#6B7280]">{r.sku} • {r.explanation}</div>
                  </td>
                  <td className="p-3 text-right">{r.current_stock}</td>
                  <td className="p-3 text-right">{r.forecast_demand}</td>
                  <td className="p-3 text-right">{r.safety_stock}</td>
                  <td className="p-3 text-right font-semibold text-[#16A394]">{r.expected_resellable_returns}</td>
                  <td className="p-3 text-right text-[#6B7280]">{r.reorder_without_returns}</td>
                  <td className="p-3 text-right font-bold text-[#6D5EF8]">{r.recommended_reorder}</td>
                  <td className="p-3">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase ${
                        r.status_flag === "stockout_risk"
                          ? "bg-red-50 text-[#DC2626]"
                          : r.status_flag === "reorder_needed"
                          ? "bg-amber-50 text-[#D97706]"
                          : "bg-[#E6F7F5] text-[#16A394]"
                      }`}
                    >
                      {r.status_flag.replace("_", " ")}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
