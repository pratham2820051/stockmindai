import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/services/api";
import type { Product } from "@/types";

export function SellerInventoryPage() {
  const { data, isLoading } = useQuery<{ items: Product[] }>({
    queryKey: ["seller-inventory"],
    queryFn: () => apiRequest("/catalog/products?page_size=100"),
  });

  const items = data?.items ?? [];
  const lowStock = items.filter((p) => p.stock_quantity <= p.reorder_point);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Inventory Health</h1>
        <p className="text-xs text-[#6B7280] mt-1">
          {lowStock.length} SKUs currently at or below reorder point
        </p>
      </div>

      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Loading inventory...</div>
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
              {items.map((p) => {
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
