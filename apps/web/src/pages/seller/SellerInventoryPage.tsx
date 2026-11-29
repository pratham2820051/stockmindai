import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { apiRequest } from "@/services/api";
import type { Product } from "@/types";

type HealthFilter = "all" | "low" | "out" | "healthy";
type StockSort = "default" | "stock_asc" | "stock_desc";

export function SellerInventoryPage() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("all");
  const [health, setHealth] = useState<HealthFilter>("all");
  const [sortBy, setSortBy] = useState<StockSort>("default");

  const { data, isLoading } = useQuery<{ items: Product[] }>({
    queryKey: ["seller-inventory"],
    queryFn: () => apiRequest("/catalog/products?page_size=100"),
  });

  const items = data?.items ?? [];
  const lowStock = items.filter((p) => p.stock_quantity <= p.reorder_point);
  const outOfStock = items.filter((p) => p.stock_quantity <= 0);
  const healthyStock = items.filter((p) => p.stock_quantity > p.reorder_point);

  const categories = useMemo(
    () => Array.from(new Set(items.map((p) => p.category_name).filter(Boolean))).sort(),
    [items]
  );

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = items.filter((p) => {
      if (q && !p.name.toLowerCase().includes(q) && !p.sku.toLowerCase().includes(q)) return false;
      if (category !== "all" && p.category_name !== category) return false;
      if (health === "low" && p.stock_quantity > p.reorder_point) return false;
      if (health === "out" && p.stock_quantity > 0) return false;
      if (health === "healthy" && p.stock_quantity <= p.reorder_point) return false;
      return true;
    });
    if (sortBy === "stock_asc") {
      list = [...list].sort((a, b) => a.stock_quantity - b.stock_quantity);
    } else if (sortBy === "stock_desc") {
      list = [...list].sort((a, b) => b.stock_quantity - a.stock_quantity);
    }
    return list;
  }, [items, search, category, health, sortBy]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold">Inventory Health</h1>
          <p className="text-xs text-[#6B7280] mt-1">
            {lowStock.length} SKUs currently at or below reorder point
          </p>
        </div>

        {/* Health Status Filter Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          {(
            [
              { key: "all", label: `All (${items.length})` },
              { key: "low", label: `Low Stock (${lowStock.length})` },
              { key: "out", label: `Out of Stock (${outOfStock.length})` },
              { key: "healthy", label: `Healthy (${healthyStock.length})` },
            ] as const
          ).map((tab) => (
            <button
              key={tab.key}
              type="button"
              onClick={() => setHealth(tab.key)}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                health === tab.key
                  ? "bg-[#6D5EF8] text-white"
                  : "border border-[#E5E7EB] bg-white text-[#6B7280] hover:border-[#6D5EF8]"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Search, Category & Sort Controls */}
      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-[#E5E7EB] bg-white p-3">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-[#6B7280]" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by SKU or product name..."
            className="w-full rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] py-1.5 pl-8 pr-3 text-xs outline-none focus:border-[#6D5EF8] focus:bg-white"
          />
        </div>
        <select
          aria-label="Filter by category"
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-1.5 text-xs font-medium outline-none focus:border-[#6D5EF8]"
        >
          <option value="all">All Categories</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat}
            </option>
          ))}
        </select>
        <select
          aria-label="Sort inventory"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as StockSort)}
          className="rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-1.5 text-xs font-medium outline-none focus:border-[#6D5EF8]"
        >
          <option value="default">Default Order</option>
          <option value="stock_asc">Lowest Stock First</option>
          <option value="stock_desc">Highest Stock First</option>
        </select>
        {(search || category !== "all" || health !== "all" || sortBy !== "default") && (
          <button
            type="button"
            onClick={() => {
              setSearch("");
              setCategory("all");
              setHealth("all");
              setSortBy("default");
            }}
            className="text-xs font-semibold text-[#6D5EF8] hover:underline px-2"
          >
            Reset
          </button>
        )}
      </div>

      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Loading inventory...</div>
        ) : filteredItems.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#6B7280]">
            No inventory items match the selected filters.
          </div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                <th className="p-3">SKU</th>
                <th className="p-3">Product</th>
                <th className="p-3">Category</th>
                <th className="p-3 text-right">Available Stock</th>
                <th className="p-3 text-right">Reorder Point</th>
                <th className="p-3 text-right">Safety Stock</th>
                <th className="p-3 text-right">Lead Time</th>
                <th className="p-3">Health</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {filteredItems.map((p) => {
                const isLow = p.stock_quantity <= p.reorder_point;
                return (
                  <tr key={p.id}>
                    <td className="p-3 font-mono text-[#6B7280]">{p.sku}</td>
                    <td className="p-3 font-semibold">
                      <div className="flex items-center gap-3">
                        <img
                          src={p.images[0]?.url || "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=200&q=80"}
                          alt={p.name}
                          className="h-10 w-10 rounded-lg object-cover bg-[#F7F7F5] border border-[#E5E7EB] shrink-0"
                        />
                        <span>{p.name}</span>
                      </div>
                    </td>
                    <td className="p-3">{p.category_name}</td>
                    <td className="p-3 text-right font-bold">{p.stock_quantity}</td>
                    <td className="p-3 text-right">{p.reorder_point}</td>
                    <td className="p-3 text-right">{p.safety_stock}</td>
                    <td className="p-3 text-right">{p.lead_time_days}d</td>
                    <td className="p-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                          isLow ? "bg-red-50 text-[#DC2626]" : "bg-[#E6F7F5] text-[#16A394]"
                        }`}
                      >
                        {isLow ? "Low Stock" : "Healthy"}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
