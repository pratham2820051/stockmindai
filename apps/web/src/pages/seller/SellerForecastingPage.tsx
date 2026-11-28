import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AreaChart,
  Area,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { RefreshCw, TrendingUp } from "lucide-react";
import { apiRequest } from "@/services/api";

export function SellerForecastingPage() {
  const qc = useQueryClient();
  const [selectedProductId, setSelectedProductId] = useState<number | null>(null);

  const { data, isLoading } = useQuery<any>({
    queryKey: ["seller-forecasting"],
    queryFn: () => apiRequest("/seller/forecasting"),
  });

  const runMutation = useMutation({
    mutationFn: () => apiRequest("/seller/forecasting/run?horizon_days=7", { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-forecasting"] }),
  });

  if (isLoading || !data) {
    return <div className="py-10 text-sm text-[#6B7280]">Loading ML demand forecasts...</div>;
  }

  const results = data.results || [];
  const activeItem = results.find((r: any) => r.product_id === selectedProductId) || results[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold">AI Demand Forecasting</h1>
          <p className="text-xs text-[#6B7280] mt-1">
            Chronological 7-day SKU demand prediction with holdout validation metrics
          </p>
        </div>
        <button
          type="button"
          onClick={() => runMutation.mutate()}
          disabled={runMutation.isPending}
          className="inline-flex items-center gap-2 rounded-xl bg-[#6D5EF8] px-4 py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${runMutation.isPending ? "animate-spin" : ""}`} />
          Re-run Forecast Pipeline
        </button>
      </div>

      {/* Model Evaluation Summary */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Model</div>
          <div className="mt-1 font-display text-sm font-bold text-[#6D5EF8]">{data.run.model_name}</div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Validation MAE (14d holdout)</div>
          <div className="mt-1 font-display text-xl font-bold tabular-nums">
            {data.run.mae ?? "N/A"} <span className="text-xs font-normal text-[#6B7280]">(vs {data.run.baseline_mae ?? "N/A"} baseline)</span>
          </div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">WAPE</div>
          <div className="mt-1 font-display text-xl font-bold tabular-nums">
            {data.run.wape !== null ? `${data.run.wape}%` : "N/A"}
          </div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Horizon</div>
          <div className="mt-1 font-display text-xl font-bold tabular-nums">{data.run.horizon_days} Days</div>
        </div>
      </div>

      {activeItem && (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-base font-bold flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-[#6D5EF8]" />
                {activeItem.name} ({activeItem.sku})
              </h2>
              <p className="text-xs text-[#6B7280] mt-0.5">{activeItem.explanation}</p>
            </div>
            <select
              value={activeItem.product_id}
              onChange={(e) => setSelectedProductId(Number(e.target.value))}
              className="rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-1.5 text-xs font-medium"
            >
              {results.map((r: any) => (
                <option key={r.product_id} value={r.product_id}>
                  {r.name} ({r.forecast_units} units)
                </option>
              ))}
            </select>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={activeItem.daily_breakdown}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Area type="monotone" dataKey="predicted_units" stroke="#6D5EF8" fill="#EFEFFD" strokeWidth={2.5} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
              <th className="p-3">Product</th>
              <th className="p-3">SKU</th>
              <th className="p-3 text-right">Current Stock</th>
              <th className="p-3 text-right">7-Day Forecast</th>
              <th className="p-3">Data Sufficiency</th>
              <th className="p-3">Stock Risk</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
            {results.map((r: any) => (
              <tr
                key={r.product_id}
                onClick={() => setSelectedProductId(r.product_id)}
                className="cursor-pointer hover:bg-[#F7F7F5]"
              >
                <td className="p-3 font-semibold">{r.name}</td>
                <td className="p-3 text-[#6B7280]">{r.sku}</td>
                <td className="p-3 text-right">{r.current_stock}</td>
                <td className="p-3 text-right font-bold text-[#6D5EF8]">{r.forecast_units}</td>
                <td className="p-3">
                  <span className="rounded-full bg-[#F7F7F5] px-2 py-0.5 text-[11px]">{r.data_sufficiency}</span>
                </td>
                <td className="p-3">
                  {r.low_stock_risk ? (
                    <span className="rounded-full bg-red-50 px-2.5 py-0.5 text-[11px] font-semibold text-[#DC2626]">
                      Low Stock Risk
                    </span>
                  ) : (
                    <span className="rounded-full bg-[#E6F7F5] px-2.5 py-0.5 text-[11px] font-semibold text-[#16A394]">
                      Covered
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
