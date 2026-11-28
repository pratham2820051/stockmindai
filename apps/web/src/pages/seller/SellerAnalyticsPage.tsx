import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Upload } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";

export function SellerAnalyticsPage() {
  const qc = useQueryClient();
  const [granularity, setGranularity] = useState<"daily" | "weekly" | "monthly">("daily");
  const [importMsg, setImportMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery<any>({
    queryKey: ["seller-analytics", granularity],
    queryFn: () => apiRequest(`/seller/analytics/sales?granularity=${granularity}&days=90`),
    placeholderData: (prev: any) => prev,
  });

  const { data: imports = [] } = useQuery<any[]>({
    queryKey: ["hadoop-imports"],
    queryFn: () => apiRequest("/seller/analytics/imports"),
  });

  const uploadMutation = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return apiRequest<any>("/seller/analytics/import", { method: "POST", body: form });
    },
    onSuccess: (res) => {
      setImportMsg(`Imported ${res.records_count} Hadoop/Hive aggregate rows from ${res.source_name}.`);
      qc.invalidateQueries({ queryKey: ["hadoop-imports"] });
    },
    onError: (err: any) => setImportMsg(err.message),
  });

  if (isLoading || !data) {
    return <div className="py-10 text-sm text-[#6B7280]">Loading sales intelligence...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold">Product Sales Intelligence</h1>
          <p className="text-xs text-[#6B7280] mt-1">
            Historical rankings, category revenue share, customer repeat metrics & Hadoop CSV/JSON import
          </p>
        </div>
        <div className="flex items-center gap-2">
          {(["daily", "weekly", "monthly"] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setGranularity(g)}
              className={`rounded-full px-3 py-1 text-xs font-semibold capitalize transition ${
                granularity === g ? "bg-[#6D5EF8] text-white" : "border border-[#E5E7EB] bg-white text-[#6B7280]"
              }`}
            >
              {g}
            </button>
          ))}
        </div>
      </div>

      {/* Customer Analytics */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Unique Customers</div>
          <div className="mt-1 font-display text-2xl font-bold tabular-nums">{data.customers.unique_customers}</div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Repeat Customers</div>
          <div className="mt-1 font-display text-2xl font-bold tabular-nums">
            {data.customers.repeat_customers} ({data.customers.repeat_rate_pct}%)
          </div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Avg Order Value</div>
          <div className="mt-1 font-display text-2xl font-bold tabular-nums">
            {formatINR(data.customers.average_order_value)}
          </div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Purchase Frequency</div>
          <div className="mt-1 font-display text-2xl font-bold tabular-nums">
            {data.customers.purchasing_frequency}x
          </div>
        </div>
      </div>

      {/* Trends & Categories */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-base font-bold mb-4">Sales Trends ({granularity})</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.trends}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="period" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="revenue" fill="#6D5EF8" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-base font-bold mb-4">Category Contribution</h2>
          <div className="space-y-3">
            {data.categories.map((c: any) => (
              <div key={c.category_id} className="text-xs">
                <div className="flex justify-between font-semibold mb-1">
                  <span>{c.category}</span>
                  <span className="tabular-nums">
                    {formatINR(c.revenue)} ({c.revenue_share_pct}%)
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-[#F7F7F5] overflow-hidden">
                  <div className="h-full bg-[#16A394]" style={{ width: `${c.revenue_share_pct}%` }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Top 10 vs Bottom 10 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-base font-bold mb-3">Top 10 Best-Selling Products</h2>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] text-[#6B7280]">
                <th className="py-2">Product</th>
                <th className="py-2 text-right">Units</th>
                <th className="py-2 text-right">Revenue</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {data.top_products.map((p: any) => (
                <tr key={p.product_id}>
                  <td className="py-2 font-medium">{p.name}</td>
                  <td className="py-2 text-right font-bold text-[#16A394]">{p.units_sold}</td>
                  <td className="py-2 text-right">{formatINR(p.revenue)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-base font-bold mb-3">Bottom 10 Slow-Moving Products</h2>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] text-[#6B7280]">
                <th className="py-2">Product</th>
                <th className="py-2 text-right">Units</th>
                <th className="py-2 text-right">Stock</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {data.bottom_products.map((p: any) => (
                <tr key={p.product_id}>
                  <td className="py-2 font-medium">{p.name}</td>
                  <td className="py-2 text-right text-[#D97706] font-bold">{p.units_sold}</td>
                  <td className="py-2 text-right">{p.stock_quantity}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Hadoop MapReduce / Hive Importer */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h2 className="font-display text-base font-bold">Hadoop MapReduce / Hive Aggregate Importer</h2>
            <p className="text-xs text-[#6B7280] mt-0.5">
              Import CSV or JSON aggregate outputs (<code>sku, product_name, category_name, period_date, units_sold, revenue</code>)
            </p>
          </div>
          <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-[#EFEFFD] px-4 py-2 text-xs font-semibold text-[#6D5EF8] hover:bg-[#6D5EF8] hover:text-white transition">
            <Upload className="h-4 w-4" />
            Upload CSV / JSON
            <input
              type="file"
              accept=".csv,.json"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) uploadMutation.mutate(file);
              }}
            />
          </label>
        </div>
        {importMsg && <div className="mt-3 text-xs font-semibold text-[#16A394]">{importMsg}</div>}
        {imports.length > 0 && (
          <div className="mt-4 text-xs text-[#6B7280]">
            Recent imports: {imports.map((b) => `${b.source_name} (${b.records_count} rows)`).join(" • ")}
          </div>
        )}
      </div>
    </div>
  );
}
