import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, formatINR } from "@/services/api";
import type { Order } from "@/types";

export function SellerOrdersPage() {
  const qc = useQueryClient();
  const { data: orders = [], isLoading } = useQuery<Order[]>({
    queryKey: ["seller-orders"],
    queryFn: () => apiRequest<Order[]>("/orders/seller"),
  });

  const statusMutation = useMutation({
    mutationFn: (vars: { id: number; status: string }) =>
      apiRequest(`/orders/seller/${vars.id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status: vars.status }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["seller-orders"] }),
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Order Management</h1>
        <p className="text-xs text-[#6B7280] mt-1">Safe status transitions without double-deducting inventory</p>
      </div>

      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Loading orders...</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                <th className="p-3">Order #</th>
                <th className="p-3">Customer</th>
                <th className="p-3">Items</th>
                <th className="p-3">Payment</th>
                <th className="p-3 text-right">Total</th>
                <th className="p-3">Status</th>
                <th className="p-3">Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {orders.slice(0, 50).map((o) => (
                <tr key={o.id}>
                  <td className="p-3 font-bold">{o.order_number}</td>
                  <td className="p-3">
                    <div>{o.customer_name}</div>
                    <div className="text-[11px] text-[#6B7280]">{o.customer_email}</div>
                  </td>
                  <td className="p-3">
                    <div className="flex items-center gap-2.5">
                      {o.items[0] && (
                        <img
                          src={
                            o.items[0].image_url ||
                            "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=200&q=80"
                          }
                          alt={o.items[0].product_name}
                          className="h-9 w-9 rounded-lg object-cover bg-[#F7F7F5] border border-[#E5E7EB] shrink-0"
                        />
                      )}
                      <div>
                        <div className="font-medium text-[#171717] line-clamp-1 max-w-[180px]">
                          {o.items[0]?.product_name || "Order items"}
                        </div>
                        <div className="text-[11px] text-[#6B7280]">
                          {o.items.reduce((acc, i) => acc + i.quantity, 0)} units
                          {o.items.length > 1 ? ` (+${o.items.length - 1} more)` : ""}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="p-3 uppercase text-[11px]">{o.payment_status}</td>
                  <td className="p-3 text-right font-semibold">{formatINR(o.total_amount)}</td>
                  <td className="p-3">
                    <select
                      value={o.status}
                      onChange={(e) => statusMutation.mutate({ id: o.id, status: e.target.value })}
                      className="rounded-lg border border-[#E5E7EB] bg-white px-2 py-1 text-xs font-medium"
                    >
                      {["placed", "confirmed", "packed", "shipped", "delivered", "cancelled"].map((s) => (
                        <option key={s} value={s}>{s}</option>
                      ))}
                    </select>
                  </td>
                  <td className="p-3 text-[#6B7280]">{new Date(o.created_at).toLocaleDateString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
