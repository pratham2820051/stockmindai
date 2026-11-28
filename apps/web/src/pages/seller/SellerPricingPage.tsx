import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BadgePercent, Calculator, Check } from "lucide-react";
import { apiRequest, formatINR } from "@/services/api";

export function SellerPricingPage() {
  const qc = useQueryClient();
  const [selected, setSelected] = useState<any | null>(null);
  const [proposedPrice, setProposedPrice] = useState(1499);
  const [expectedUnits, setExpectedUnits] = useState(30);
  const [discountPct, setDiscountPct] = useState(0);
  const [approvalMsg, setApprovalMsg] = useState<string | null>(null);

  const { data, isLoading } = useQuery<{ items: any[]; limitations_note: string }>({
    queryKey: ["seller-pricing"],
    queryFn: () => apiRequest("/seller/pricing/overview"),
  });

  const { data: history = [] } = useQuery<any[]>({
    queryKey: ["seller-pricing-history"],
    queryFn: () => apiRequest("/seller/pricing/history"),
  });

  const simMutation = useMutation({
    mutationFn: (payload: any) =>
      apiRequest<any>("/seller/pricing/simulate", { method: "POST", body: JSON.stringify(payload) }),
  });

  const approveMutation = useMutation({
    mutationFn: (payload: { product_id: number; new_price: number; reason: string }) =>
      apiRequest<any>("/seller/pricing/approve", { method: "POST", body: JSON.stringify(payload) }),
    onSuccess: (res) => {
      setApprovalMsg(`Approved price update: ${formatINR(res.old_price)} → ${formatINR(res.new_price)}`);
      qc.invalidateQueries({ queryKey: ["seller-pricing"] });
      qc.invalidateQueries({ queryKey: ["seller-pricing-history"] });
      qc.invalidateQueries({ queryKey: ["products"] });
    },
  });

  const activeProd = selected || data?.items?.[0];
  const sim = simMutation.data;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <BadgePercent className="h-6 w-6 text-[#6D5EF8]" /> AI Pricing Advisor
        </h1>
        <p className="text-xs text-[#6B7280] mt-1">{data?.limitations_note}</p>
      </div>

      {/* Pricing Simulator */}
      {activeProd && (
        <div className="rounded-2xl border border-[#6D5EF8]/30 bg-gradient-to-br from-[#EFEFFD]/50 to-[#E6F7F5]/50 p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-base font-bold flex items-center gap-2">
              <Calculator className="h-4 w-4 text-[#6D5EF8]" /> Pricing Simulator — {activeProd.name}
            </h2>
            <span className="rounded-full bg-white px-3 py-0.5 text-[11px] font-semibold text-[#6D5EF8]">
              Scenario Outputs Are Estimates
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <label className="block font-semibold mb-1">Proposed Price (INR)</label>
              <input
                type="number"
                value={proposedPrice}
                onChange={(e) => setProposedPrice(Number(e.target.value))}
                className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">Promotional Discount (%)</label>
              <input
                type="number"
                value={discountPct}
                onChange={(e) => setDiscountPct(Number(e.target.value))}
                className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">Expected Units Assumed</label>
              <input
                type="number"
                value={expectedUnits}
                onChange={(e) => setExpectedUnits(Number(e.target.value))}
                className="w-full rounded-xl border border-[#E5E7EB] bg-white px-3 py-2 tabular-nums"
              />
            </div>
            <div className="flex items-end gap-2">
              <button
                type="button"
                onClick={() =>
                  simMutation.mutate({
                    cost_price: activeProd.cost_price,
                    proposed_price: proposedPrice,
                    expected_units: expectedUnits,
                    discount_pct: discountPct,
                  })
                }
                className="flex-1 rounded-xl bg-[#171717] py-2 text-xs font-semibold text-white hover:bg-[#6D5EF8]"
              >
                Simulate
              </button>
              <button
                type="button"
                onClick={() =>
                  approveMutation.mutate({
                    product_id: activeProd.product_id,
                    new_price: Math.round(proposedPrice * (1 - discountPct / 100)),
                    reason: `Seller approved (${activeProd.recommended_action})`,
                  })
                }
                className="flex-1 inline-flex items-center justify-center gap-1 rounded-xl bg-[#6D5EF8] py-2 text-xs font-semibold text-white hover:bg-[#5B4AE6]"
              >
                <Check className="h-3.5 w-3.5" /> Approve
              </button>
            </div>
          </div>

          {sim && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs tabular-nums">
              <div className="rounded-xl bg-white p-3 border border-[#E5E7EB]">
                <div className="text-[#6B7280]">Effective Price</div>
                <div className="font-bold text-base">{formatINR(sim.effective_price)}</div>
              </div>
              <div className="rounded-xl bg-white p-3 border border-[#E5E7EB]">
                <div className="text-[#6B7280]">Gross Margin % (Est.)</div>
                <div className="font-bold text-base text-[#16A394]">
                  {sim.gross_margin_pct !== null ? `${sim.gross_margin_pct}%` : "Cost missing"}
                </div>
              </div>
              <div className="rounded-xl bg-white p-3 border border-[#E5E7EB]">
                <div className="text-[#6B7280]">Scenario Revenue (Est.)</div>
                <div className="font-bold text-base">{formatINR(sim.scenario_revenue)}</div>
              </div>
              <div className="rounded-xl bg-white p-3 border border-[#E5E7EB]">
                <div className="text-[#6B7280]">Scenario Profit (Est.)</div>
                <div className="font-bold text-base text-[#6D5EF8]">
                  {sim.scenario_gross_profit !== null ? formatINR(sim.scenario_gross_profit) : "N/A"}
                </div>
              </div>
            </div>
          )}

          {approvalMsg && <div className="text-xs font-semibold text-[#16A394]">{approvalMsg}</div>}
        </div>
      )}

      {/* Product Pricing Table */}
      <div className="rounded-2xl border border-[#E5E7EB] bg-white overflow-x-auto">
        {isLoading ? (
          <div className="p-6 text-sm text-[#6B7280]">Analyzing product pricing...</div>
        ) : (
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
                <th className="p-3">Product</th>
                <th className="p-3 text-right">Price</th>
                <th className="p-3 text-right">Cost</th>
                <th className="p-3 text-right">Margin</th>
                <th className="p-3 text-right">Velocity / Stock</th>
                <th className="p-3">Suggested Range</th>
                <th className="p-3">Action</th>
                <th className="p-3 text-right">Select</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
              {(data?.items ?? []).map((it) => (
                <tr key={it.product_id} className="hover:bg-[#F7F7F5]">
                  <td className="p-3">
                    <div className="font-semibold">{it.name}</div>
                    <div className="text-[11px] text-[#6B7280]">{it.explanation}</div>
                  </td>
                  <td className="p-3 text-right font-bold">{formatINR(it.current_price)}</td>
                  <td className="p-3 text-right">{it.cost_price ? formatINR(it.cost_price) : "Missing"}</td>
                  <td className="p-3 text-right">{it.gross_margin_pct !== null ? `${it.gross_margin_pct}%` : "N/A"}</td>
                  <td className="p-3 text-right">{it.sales_velocity} / {it.stock_quantity}</td>
                  <td className="p-3 font-semibold text-[#6D5EF8]">
                    {formatINR(it.suggested_min_price)} – {formatINR(it.suggested_max_price)}
                  </td>
                  <td className="p-3">
                    <span className="rounded-full bg-[#EFEFFD] px-2 py-0.5 text-[10px] font-semibold text-[#6D5EF8]">
                      {it.recommended_action.replace(/_/g, " ")}
                    </span>
                  </td>
                  <td className="p-3 text-right">
                    <button
                      type="button"
                      onClick={() => {
                        setSelected(it);
                        setProposedPrice(it.suggested_max_price);
                        setDiscountPct(0);
                      }}
                      className="font-semibold text-[#6D5EF8] hover:underline"
                    >
                      Simulate
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Price Change Audit History */}
      {history.length > 0 && (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-sm font-bold mb-3">Approved Price Change Audit Log</h2>
          <div className="space-y-2 text-xs tabular-nums">
            {history.slice(0, 8).map((h) => (
              <div key={h.id} className="flex justify-between border-b border-[#E5E7EB] pb-2">
                <span>
                  <strong>{h.product_name}</strong> ({h.sku}): {formatINR(h.old_price)} →{" "}
                  <strong className="text-[#6D5EF8]">{formatINR(h.new_price)}</strong> — {h.reason}
                </span>
                <span className="text-[#6B7280]">{new Date(h.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
