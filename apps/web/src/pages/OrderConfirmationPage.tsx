import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, Package } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";
import type { Order } from "@/types";

export function OrderConfirmationPage() {
  const { id } = useParams<{ id: string }>();
  const { data: order, isLoading } = useQuery<Order>({
    queryKey: ["order-confirm", id],
    queryFn: () => apiRequest<Order>(`/orders/public/${id}`),
    enabled: Boolean(id),
  });

  if (isLoading || !order) {
    return <div className="mx-auto max-w-3xl px-4 py-16 text-sm text-[#6B7280]">Loading order confirmation...</div>;
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <div className="rounded-3xl border border-[#E5E7EB] bg-white p-8 shadow-xs">
        <div className="flex items-center gap-3 text-[#16A394]">
          <CheckCircle2 className="h-8 w-8" />
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider">Order Confirmed</div>
            <h1 className="font-display text-2xl font-bold text-[#171717]">Thank you, {order.customer_name}!</h1>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-2 sm:grid-cols-4 gap-4 rounded-2xl bg-[#F7F7F5] p-4 text-xs">
          <div>
            <div className="text-[#6B7280]">Order Number</div>
            <div className="font-bold mt-0.5">{order.order_number}</div>
          </div>
          <div>
            <div className="text-[#6B7280]">Status</div>
            <div className="font-bold uppercase mt-0.5 text-[#6D5EF8]">{order.status}</div>
          </div>
          <div>
            <div className="text-[#6B7280]">Payment</div>
            <div className="font-bold uppercase mt-0.5">{order.payment_status}</div>
          </div>
          <div>
            <div className="text-[#6B7280]">Total</div>
            <div className="font-bold mt-0.5 tabular-nums">{formatINR(order.total_amount)}</div>
          </div>
        </div>

        <div className="mt-6">
          <h2 className="font-display text-sm font-bold flex items-center gap-2 mb-3">
            <Package className="h-4 w-4 text-[#6D5EF8]" /> Items Ordered
          </h2>
          <div className="divide-y divide-[#E5E7EB] border-y border-[#E5E7EB]">
            {order.items.map((it) => (
              <div key={it.id} className="py-3 flex justify-between text-sm">
                <div>
                  <div className="font-medium">{it.product_name}</div>
                  <div className="text-xs text-[#6B7280]">SKU: {it.sku} • Size: {it.size} • Qty: {it.quantity}</div>
                </div>
                <div className="font-semibold tabular-nums">{formatINR(it.line_total)}</div>
              </div>
            ))}
          </div>
        </div>

        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            to="/shop"
            className="rounded-full bg-[#6D5EF8] px-6 py-2.5 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
          >
            Continue Shopping
          </Link>
          <Link
            to="/account/orders"
            className="rounded-full border border-[#E5E7EB] px-6 py-2.5 text-xs font-semibold text-[#171717] hover:border-[#6D5EF8] transition"
          >
            View My Orders
          </Link>
        </div>
      </div>
    </div>
  );
}
