import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCcw, RefreshCw } from "lucide-react";
import { useAuth } from "@/hooks/useAuth";
import { apiRequest, formatINR } from "@/services/api";
import type { Order } from "@/types";

export function AccountPage() {
  const { user } = useAuth();
  if (!user) return <div className="mx-auto max-w-4xl px-4 py-12 text-sm">Please sign in to view your account.</div>;

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 space-y-6">
      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-6">
        <h1 className="font-display text-2xl font-bold">My Profile</h1>
        <div className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-4 text-sm">
          <div>
            <div className="text-xs text-[#6B7280]">Name</div>
            <div className="font-semibold">{user.full_name}</div>
          </div>
          <div>
            <div className="text-xs text-[#6B7280]">Email</div>
            <div className="font-semibold">{user.email}</div>
          </div>
          <div>
            <div className="text-xs text-[#6B7280]">Role</div>
            <div className="font-semibold uppercase text-[#6D5EF8]">{user.role}</div>
          </div>
        </div>
        <div className="mt-6 flex gap-3">
          <Link to="/account/orders" className="rounded-full bg-[#6D5EF8] px-5 py-2 text-xs font-semibold text-white">
            View Order History & Returns
          </Link>
          {(user.role === "seller" || user.role === "admin") && (
            <Link to="/seller" className="rounded-full bg-[#EFEFFD] px-5 py-2 text-xs font-semibold text-[#6D5EF8]">
              Open Seller OS
            </Link>
          )}
        </div>
      </div>
    </div>
  );
}

export function AccountOrdersPage() {
  const { data: orders = [], isLoading } = useQuery<Order[]>({
    queryKey: ["my-orders"],
    queryFn: () => apiRequest<Order[]>("/orders/my"),
  });

  const { data: myReturns = [] } = useQuery<any[]>({
    queryKey: ["my-returns"],
    queryFn: () => apiRequest<any[]>("/returns/my"),
  });

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 space-y-10">
      <div>
        <h1 className="font-display text-2xl font-bold mb-6">Order History</h1>
        {isLoading ? (
          <div className="text-sm text-[#6B7280]">Loading orders...</div>
        ) : orders.length === 0 ? (
          <div className="text-sm text-[#6B7280]">No orders yet.</div>
        ) : (
          <div className="space-y-4">
            {orders.map((o) => (
              <Link
                key={o.id}
                to={`/account/orders/${o.id}`}
                className="block rounded-2xl border border-[#E5E7EB] bg-white p-5 hover:border-[#6D5EF8] transition"
              >
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <div className="font-display text-sm font-bold">{o.order_number}</div>
                    <div className="text-xs text-[#6B7280]">{new Date(o.created_at).toLocaleString()}</div>
                  </div>
                  <div className="flex items-center gap-4">
                    <span className="rounded-full bg-[#EFEFFD] px-3 py-1 text-xs font-semibold text-[#6D5EF8] uppercase">
                      {o.status}
                    </span>
                    <span className="font-bold tabular-nums">{formatINR(o.total_amount)}</span>
                  </div>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>

      {/* Customer Returns & Exchanges History */}
      <div>
        <h2 className="font-display text-xl font-bold flex items-center gap-2 mb-4">
          <RotateCcw className="h-5 w-5 text-[#6D5EF8]" /> My Returns & Exchanges
        </h2>
        {myReturns.length === 0 ? (
          <div className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-5 text-xs text-[#6B7280]">
            No return or exchange requests submitted yet. Open any delivered order above to request a return or exchange.
          </div>
        ) : (
          <div className="space-y-3">
            {myReturns.map((r) => (
              <div key={r.id} className="rounded-2xl border border-[#E5E7EB] bg-white p-4 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-bold text-sm">
                    {r.request_type.toUpperCase()} #{r.id} • Order {r.order_number}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-[#EFEFFD] px-2.5 py-0.5 font-semibold text-[#6D5EF8] uppercase">
                      {r.status}
                    </span>
                    {r.request_type === "return" && (
                      <span className="rounded-full bg-[#E6F7F5] px-2.5 py-0.5 font-semibold text-[#16A394]">
                        Refund: {r.mock_refund_status} ({formatINR(r.mock_refund_amount)})
                      </span>
                    )}
                    {r.request_type === "exchange" && (
                      <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-semibold text-[#D97706]">
                        Exchange: {r.exchange_status}
                      </span>
                    )}
                  </div>
                </div>
                <div className="text-[#6B7280]">
                  Reason: {r.reason} • Items: {r.items.map((i: any) => `${i.product_name} (×${i.quantity})`).join(", ")}
                </div>
                {r.seller_decision_reason && (
                  <div className="text-[#171717]">Seller note: {r.seller_decision_reason}</div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function OrderDetailPage() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [selectedPid, setSelectedPid] = useState<number | null>(null);
  const [reqType, setReqType] = useState<"return" | "exchange">("return");
  const [reason, setReason] = useState("Wrong size");
  const [notes, setNotes] = useState("");
  const [imageUrl, setImageUrl] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const { data: order, isLoading } = useQuery<Order>({
    queryKey: ["my-order", id],
    queryFn: () => apiRequest<Order>(`/orders/my/${id}`),
    enabled: Boolean(id),
  });

  const { data: policy } = useQuery<{ return_window_days: number; reasons: string[]; note: string }>({
    queryKey: ["return-policy"],
    queryFn: () => apiRequest("/returns/policy"),
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      apiRequest("/returns/my", {
        method: "POST",
        body: JSON.stringify({
          order_id: order!.id,
          product_id: selectedPid || order!.items[0].product_id,
          quantity: 1,
          request_type: reqType,
          reason,
          customer_notes: notes,
          image_urls: imageUrl.trim() ? [imageUrl.trim()] : [],
          replacement_product_id: reqType === "exchange" ? (selectedPid || order!.items[0].product_id) : null,
          idempotency_key: `cust-ret-${order!.id}-${selectedPid || order!.items[0].product_id}-${reqType}-${Date.now()}`,
        }),
      }),
    onSuccess: () => {
      setMsg(`${reqType === "exchange" ? "Exchange" : "Return"} request submitted! Track it in Order History.`);
      qc.invalidateQueries({ queryKey: ["my-returns"] });
    },
    onError: (err: any) => setMsg(err.message),
  });

  if (isLoading || !order) return <div className="mx-auto max-w-4xl px-4 py-10 text-sm">Loading order...</div>;

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 space-y-6">
      <Link to="/account/orders" className="text-xs font-semibold text-[#6D5EF8] hover:underline">
        ← Back to Orders
      </Link>

      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-6">
        <div className="flex justify-between items-center border-b border-[#E5E7EB] pb-4">
          <div>
            <h1 className="font-display text-xl font-bold">{order.order_number}</h1>
            <p className="text-xs text-[#6B7280]">{order.shipping_address}</p>
          </div>
          <span className="rounded-full bg-[#EFEFFD] px-3 py-1 text-xs font-semibold text-[#6D5EF8] uppercase">
            {order.status}
          </span>
        </div>
        <div className="mt-4 divide-y divide-[#E5E7EB]">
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

      {/* Return / Exchange Request Form for Delivered Orders */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-[#F7F7F5] p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-base font-bold flex items-center gap-2">
            <RefreshCw className="h-4 w-4 text-[#6D5EF8]" /> Request Return or Exchange
          </h2>
          <span className="text-[11px] text-[#6B7280]">
            Policy: {policy?.return_window_days ?? 14}-day window on delivered orders
          </span>
        </div>

        {order.status !== "delivered" ? (
          <p className="text-xs text-[#6B7280]">
            Returns & exchanges become available once the seller marks this order as <strong>delivered</strong>.
          </p>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              submitMutation.mutate();
            }}
            className="space-y-3 text-xs"
          >
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block font-semibold mb-1">Item</label>
                <select
                  value={selectedPid || order.items[0]?.product_id}
                  onChange={(e) => setSelectedPid(Number(e.target.value))}
                  className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                >
                  {order.items.map((it) => (
                    <option key={it.id} value={it.product_id}>{it.product_name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-1">Request Type</label>
                <select
                  value={reqType}
                  onChange={(e) => setReqType(e.target.value as "return" | "exchange")}
                  className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                >
                  <option value="return">Return (Mock Refund)</option>
                  <option value="exchange">Exchange (Replacement)</option>
                </select>
              </div>
              <div>
                <label className="block font-semibold mb-1">Reason</label>
                <select
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
                >
                  {(policy?.reasons || ["Wrong size", "Damaged product", "Incorrect item", "Quality issue", "Other"]).map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <input
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional explanation..."
                className="rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
              />
              <input
                type="url"
                value={imageUrl}
                onChange={(e) => setImageUrl(e.target.value)}
                placeholder="Optional photo URL..."
                className="rounded-xl border border-[#E5E7EB] bg-white px-3 py-2"
              />
            </div>
            {msg && <div className="font-semibold text-[#6D5EF8]">{msg}</div>}
            <button
              type="submit"
              disabled={submitMutation.isPending}
              className="rounded-xl bg-[#6D5EF8] px-5 py-2 font-semibold text-white hover:bg-[#5B4AE6] transition"
            >
              Submit {reqType === "exchange" ? "Exchange" : "Return"} Request
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
