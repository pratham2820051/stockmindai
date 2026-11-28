import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, RotateCcw } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";

export function SellerReturnsPage() {
  const qc = useQueryClient();
  const [statusTab, setStatusTab] = useState<string>("all");

  const { data, isLoading } = useQuery<any>({
    queryKey: ["seller-returns"],
    queryFn: () => apiRequest("/seller/returns"),
  });

  const { data: riskData } = useQuery<any>({
    queryKey: ["seller-return-predictions"],
    queryFn: () => apiRequest("/seller/returns/predictions"),
  });

  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ["seller-returns"] });
    qc.invalidateQueries({ queryKey: ["seller-recommendations"] });
    qc.invalidateQueries({ queryKey: ["seller-inventory"] });
  };

  const decisionMutation = useMutation({
    mutationFn: (vars: { returnId: number; decision: "approve" | "reject"; reason: string }) =>
      apiRequest(`/seller/returns/${vars.returnId}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision: vars.decision, reason: vars.reason }),
      }),
    onSuccess: refreshAll,
  });

  const receiveMutation = useMutation({
    mutationFn: (returnId: number) =>
      apiRequest(`/seller/returns/${returnId}/receive`, { method: "POST" }),
    onSuccess: refreshAll,
  });

  const resolveMutation = useMutation({
    mutationFn: (vars: { itemId: number; condition: string; outcome: string; qty: number }) =>
      apiRequest(`/seller/returns/items/${vars.itemId}/resolve`, {
        method: "POST",
        body: JSON.stringify({
          condition: vars.condition,
          inspection_outcome: vars.outcome,
          resellable_quantity: vars.qty,
          complete_mock_refund: true,
          dispatch_exchange: true,
        }),
      }),
    onSuccess: refreshAll,
  });

  if (isLoading || !data) {
    return <div className="py-10 text-sm text-[#6B7280]">Loading Returns & Exchanges Management...</div>;
  }

  const a = data.analytics;
  const allReturns = data.returns || [];
  const filteredReturns =
    statusTab === "all"
      ? allReturns
      : statusTab === "exchange"
      ? allReturns.filter((r: any) => r.request_type === "exchange")
      : allReturns.filter((r: any) => r.status === statusTab);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Returns & Exchanges Management</h1>
        <p className="text-xs text-[#6B7280] mt-1">
          Approve/reject requests, record physical receipt, inspect resellable stock (never double-counted), and track simulated return risk.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Total Requests</div>
          <div className="mt-1 font-display text-2xl font-bold tabular-nums">{a.total_returns}</div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Pending Inspections</div>
          <div className="mt-1 font-display text-2xl font-bold text-[#D97706] tabular-nums">{a.pending_inspections}</div>
        </div>
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4">
          <div className="text-xs text-[#6B7280]">Resellable Units (Pending Restock)</div>
          <div className="mt-1 font-display text-2xl font-bold text-[#16A394] tabular-nums">
            {a.resellable_pending_restock}
          </div>
        </div>
      </div>

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2">
        {["all", "requested", "approved", "received", "completed", "rejected", "exchange"].map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setStatusTab(tab)}
            className={`rounded-full px-3.5 py-1 text-xs font-semibold capitalize transition ${
              statusTab === tab ? "bg-[#6D5EF8] text-white" : "border border-[#E5E7EB] bg-white text-[#6B7280]"
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Returns & Exchanges Queue */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
        <h2 className="font-display text-base font-bold flex items-center gap-2 mb-4">
          <RotateCcw className="h-4 w-4 text-[#6D5EF8]" /> Requests Queue ({filteredReturns.length})
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] text-[#6B7280]">
                <th className="py-2">Order / Type</th>
                <th className="py-2">Product</th>
                <th className="py-2">Reason</th>
                <th className="py-2 text-right">Qty</th>
                <th className="py-2">Status / Refund</th>
                <th className="py-2 text-right">Workflow Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {filteredReturns.map((r: any) =>
                r.items.map((it: any) => (
                  <tr key={`${r.id}-${it.id}`}>
                    <td className="py-3">
                      <div className="font-semibold">{r.order_number}</div>
                      <span className="rounded bg-[#EFEFFD] px-1.5 py-0.5 text-[10px] font-semibold text-[#6D5EF8] uppercase">
                        {r.request_type}
                      </span>
                    </td>
                    <td className="py-3">
                      {it.product_name} ({it.sku})
                      {it.replacement_product_name && (
                        <div className="text-[11px] text-[#16A394]">Replacement: {it.replacement_product_name}</div>
                      )}
                    </td>
                    <td className="py-3 text-[#6B7280]">{r.reason}</td>
                    <td className="py-3 text-right">{it.quantity}</td>
                    <td className="py-3">
                      <span className="rounded-full bg-[#F7F7F5] px-2 py-0.5 text-[11px] font-semibold uppercase">
                        {r.status}
                      </span>
                      {r.mock_refund_status === "mock_refunded" && (
                        <div className="text-[10px] text-[#16A394] mt-0.5">
                          Mock Refunded ({formatINR(r.mock_refund_amount)})
                        </div>
                      )}
                      {r.exchange_status && r.exchange_status !== "none" && (
                        <div className="text-[10px] text-[#6D5EF8] mt-0.5">Exchange: {r.exchange_status}</div>
                      )}
                    </td>
                    <td className="py-3 text-right space-x-1.5">
                      {r.status === "requested" && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              decisionMutation.mutate({ returnId: r.id, decision: "approve", reason: "Approved by seller" })
                            }
                            className="rounded-lg bg-[#E6F7F5] px-2.5 py-1 text-[11px] font-semibold text-[#16A394] hover:bg-[#16A394] hover:text-white"
                          >
                            Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              decisionMutation.mutate({ returnId: r.id, decision: "reject", reason: "Outside return condition" })
                            }
                            className="rounded-lg bg-red-50 px-2.5 py-1 text-[11px] font-semibold text-[#DC2626] hover:bg-[#DC2626] hover:text-white"
                          >
                            Reject
                          </button>
                        </>
                      )}
                      {r.status === "approved" && (
                        <button
                          type="button"
                          onClick={() => receiveMutation.mutate(r.id)}
                          className="rounded-lg bg-[#EFEFFD] px-2.5 py-1 text-[11px] font-semibold text-[#6D5EF8]"
                        >
                          Mark Received
                        </button>
                      )}
                      {(r.status === "received" || r.status === "inspected") && !it.restocked_to_inventory && (
                        <>
                          <button
                            type="button"
                            onClick={() =>
                              resolveMutation.mutate({
                                itemId: it.id,
                                condition: "good",
                                outcome: "resellable",
                                qty: it.quantity,
                              })
                            }
                            className="rounded-lg bg-[#6D5EF8] px-2.5 py-1 text-[11px] font-semibold text-white"
                          >
                            Inspect Resellable & Complete
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              resolveMutation.mutate({
                                itemId: it.id,
                                condition: "damaged",
                                outcome: "scrap",
                                qty: 0,
                              })
                            }
                            className="rounded-lg bg-amber-50 px-2.5 py-1 text-[11px] font-semibold text-[#D97706]"
                          >
                            Mark Damaged
                          </button>
                        </>
                      )}
                      {(r.status === "completed" || it.restocked_to_inventory) && (
                        <span className="inline-flex items-center gap-1 text-[#16A394] text-[11px]">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Resolved
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Simulated Return-Risk AI Predictions */}
      {riskData && (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display text-base font-bold">AI Return-Risk Predictions</h2>
              <p className="text-xs text-[#6B7280]">{riskData.model_label}</p>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-3 py-1 text-[11px] font-semibold text-[#D97706]">
              <AlertCircle className="h-3.5 w-3.5" /> Simulated Demo Model (Precision: {riskData.precision ?? "N/A"}, Recall: {riskData.recall ?? "N/A"})
            </span>
          </div>
          <p className="text-xs text-[#6B7280] bg-[#F7F7F5] p-3 rounded-xl">{riskData.limitation}</p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {riskData.predictions.slice(0, 6).map((p: any) => (
              <div key={p.product_id} className="rounded-xl border border-[#E5E7EB] p-4 text-xs space-y-2">
                <div className="flex justify-between items-center">
                  <span className="font-bold text-sm">{p.name}</span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 font-semibold uppercase text-[10px] ${
                      p.risk_level === "high"
                        ? "bg-red-50 text-[#DC2626]"
                        : p.risk_level === "medium"
                        ? "bg-amber-50 text-[#D97706]"
                        : "bg-[#E6F7F5] text-[#16A394]"
                    }`}
                  >
                    {p.risk_level} risk ({Math.round(p.risk_score * 100)}%)
                  </span>
                </div>
                <div className="text-[#6B7280]">{p.top_reasons[0]}</div>
                <div className="text-[#16A394] font-medium">Suggestion: {p.recommended_actions[0]}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
