import { useQuery } from "@tanstack/react-query";
import {
  BarChart,
  Bar,
  CartesianGrid,
  LineChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AlertTriangle, Boxes, IndianRupee, Package, RotateCcw, ShoppingBag, TrendingUp } from "lucide-react";
import { useTranslation } from "react-i18next";
import { apiRequest, formatINR } from "@/services/api";

export function SellerOverviewPage() {
  const { t } = useTranslation();
  const { data, isLoading } = useQuery<any>({
    queryKey: ["seller-overview"],
    queryFn: () => apiRequest("/seller/overview"),
  });

  if (isLoading || !data) {
    return <div className="text-sm text-[#6B7280] py-10">Loading Seller OS overview...</div>;
  }

  const m = data.metrics;
  const kpis = [
    { label: t("totalRevenue"), value: formatINR(m.total_revenue), icon: IndianRupee, color: "text-[#6D5EF8] bg-[#EFEFFD]" },
    { label: t("totalOrders"), value: m.total_orders, icon: ShoppingBag, color: "text-[#16A394] bg-[#E6F7F5]" },
    { label: t("unitsSold"), value: m.units_sold, icon: TrendingUp, color: "text-[#6D5EF8] bg-[#EFEFFD]" },
    { label: t("activeProducts"), value: m.active_products, icon: Package, color: "text-[#16A394] bg-[#E6F7F5]" },
    { label: t("availableInventory"), value: m.available_inventory, icon: Boxes, color: "text-[#171717] bg-[#F7F7F5]" },
    { label: t("lowStockAlerts"), value: m.low_stock_products, icon: AlertTriangle, color: "text-[#D97706] bg-amber-50" },
    { label: t("pendingOrders"), value: m.pending_orders, icon: ShoppingBag, color: "text-[#6D5EF8] bg-[#EFEFFD]" },
    { label: t("returnRequests"), value: m.return_requests, icon: RotateCcw, color: "text-[#DC2626] bg-red-50" },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">{t("sellerOverviewTitle")}</h1>
        <p className="text-xs text-[#6B7280] mt-1">{t("sellerOverviewSubtitle")}</p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <div key={k.label} className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-[#6B7280]">{k.label}</span>
                <span className={`rounded-xl p-2 ${k.color}`}>
                  <Icon className="h-4 w-4" />
                </span>
              </div>
              <div className="mt-3 font-display text-2xl font-bold tabular-nums">{k.value}</div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-base font-bold mb-4">{t("revenueOverTime")}</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data.trends}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="period" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Line type="monotone" dataKey="revenue" stroke="#6D5EF8" strokeWidth={2.5} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-base font-bold mb-4">{t("salesByCategory")}</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.categories}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} />
                <Tooltip />
                <Bar dataKey="revenue" fill="#16A394" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
        <h2 className="font-display text-base font-bold mb-4">{t("bestSellingProducts")}</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] text-[#6B7280]">
                <th className="py-2.5">Product</th>
                <th className="py-2.5">SKU</th>
                <th className="py-2.5">Category</th>
                <th className="py-2.5 text-right">Units Sold</th>
                <th className="py-2.5 text-right">Revenue</th>
                <th className="py-2.5 text-right">Stock</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {data.top_products.map((p: any) => (
                <tr key={p.product_id}>
                  <td className="py-2.5 font-semibold">{p.name}</td>
                  <td className="py-2.5 text-[#6B7280]">{p.sku}</td>
                  <td className="py-2.5">{p.category}</td>
                  <td className="py-2.5 text-right font-semibold">{p.units_sold}</td>
                  <td className="py-2.5 text-right">{formatINR(p.revenue)}</td>
                  <td className="py-2.5 text-right">{p.stock_quantity}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
