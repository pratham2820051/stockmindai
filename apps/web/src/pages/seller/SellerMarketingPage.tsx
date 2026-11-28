import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Megaphone, Sparkles } from "lucide-react";
import { apiRequest } from "@/services/api";
import type { Product } from "@/types";

const CAMPAIGN_TYPES = [
  { id: "instagram_promotion", label: "Instagram Product Promotion", channel: "instagram" },
  { id: "instagram_caption", label: "Instagram Caption & Hashtags", channel: "instagram" },
  { id: "whatsapp_promo", label: "WhatsApp Promotional Message", channel: "whatsapp" },
  { id: "email_campaign", label: "Email Campaign", channel: "email" },
  { id: "festival_sale", label: "Festival Sale Promotion", channel: "omnichannel" },
  { id: "clearance_campaign", label: "Clearance Campaign", channel: "omnichannel" },
  { id: "new_arrival_launch", label: "New-Arrival Launch", channel: "instagram" },
];

export function SellerMarketingPage() {
  const qc = useQueryClient();
  const [productId, setProductId] = useState<number | "">("");
  const [campaignType, setCampaignType] = useState("clearance_campaign");
  const [language, setLanguage] = useState<"en" | "hi" | "kn">("en");
  const [tone, setTone] = useState("warm_modern");
  const [discountText, setDiscountText] = useState("15% OFF");
  const [audience, setAudience] = useState("Indian D2C fashion shoppers");
  const [activeCamp, setActiveCamp] = useState<any | null>(null);
  const [copiedMsg, setCopiedMsg] = useState<string | null>(null);

  const { data: prodsData } = useQuery<{ items: Product[] }>({
    queryKey: ["marketing-products"],
    queryFn: () => apiRequest("/catalog/products?page_size=50"),
  });

  const { data: suggestions } = useQuery<{ suggestions: any[] }>({
    queryKey: ["marketing-suggestions"],
    queryFn: () => apiRequest("/seller/marketing/suggestions"),
  });

  const { data: campaigns = [] } = useQuery<any[]>({
    queryKey: ["marketing-campaigns"],
    queryFn: () => apiRequest("/seller/marketing/campaigns"),
  });

  const genMutation = useMutation({
    mutationFn: () => {
      const ct = CAMPAIGN_TYPES.find((c) => c.id === campaignType);
      return apiRequest<any>("/seller/marketing/campaigns/generate", {
        method: "POST",
        body: JSON.stringify({
          product_id: productId || null,
          campaign_type: campaignType,
          channel: ct?.channel || "instagram",
          target_audience: audience,
          language,
          tone,
          discount_text: discountText,
        }),
      });
    },
    onSuccess: (res) => {
      setActiveCamp(res);
      qc.invalidateQueries({ queryKey: ["marketing-campaigns"] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { id: number; payload: any }) =>
      apiRequest<any>(`/seller/marketing/campaigns/${vars.id}`, {
        method: "PATCH",
        body: JSON.stringify(vars.payload),
      }),
    onSuccess: (res) => {
      setActiveCamp(res);
      qc.invalidateQueries({ queryKey: ["marketing-campaigns"] });
    },
  });

  const inStockProds = (prodsData?.items ?? []).filter((p) => p.stock_quantity > 0);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold flex items-center gap-2">
          <Megaphone className="h-6 w-6 text-[#6D5EF8]" /> AI Marketing Studio
        </h1>
        <p className="text-xs text-[#6B7280] mt-1">
          Inventory-aware campaign drafts in English, Hindi & Kannada. Copy or manually mark published—no auto-posting.
        </p>
      </div>

      {/* Inventory-Aware Suggestions */}
      {(suggestions?.suggestions ?? []).length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {suggestions!.suggestions.map((s) => (
            <div key={s.product_id} className="rounded-2xl border border-[#E5E7EB] bg-[#EFEFFD]/50 p-4 flex items-center justify-between gap-3">
              <div className="text-xs">
                <div className="font-bold text-[#6D5EF8]">{s.name}</div>
                <div className="text-[#6B7280] mt-0.5">{s.reason}</div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setProductId(s.product_id);
                  setCampaignType(s.recommended_campaign_type);
                }}
                className="shrink-0 rounded-xl bg-[#6D5EF8] px-3 py-1.5 text-xs font-semibold text-white"
              >
                Use SKU
              </button>
            </div>
          ))}
        </div>
      )}

      {/* Generator Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          genMutation.mutate();
        }}
        className="rounded-2xl border border-[#E5E7EB] bg-white p-6 space-y-4 text-xs"
      >
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block font-semibold mb-1">In-Stock Product</label>
            <select
              value={productId}
              onChange={(e) => setProductId(e.target.value ? Number(e.target.value) : "")}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              <option value="">General Store Collection</option>
              {inStockProds.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.stock_quantity} in stock)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold mb-1">Campaign Type</label>
            <select
              value={campaignType}
              onChange={(e) => setCampaignType(e.target.value)}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              {CAMPAIGN_TYPES.map((ct) => (
                <option key={ct.id} value={ct.id}>{ct.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-semibold mb-1">Language</label>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value as "en" | "hi" | "kn")}
              className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
            >
              <option value="en">English</option>
              <option value="hi">Hindi (हिन्दी)</option>
              <option value="kn">Kannada (ಕನ್ನಡ)</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block font-semibold mb-1">Target Audience</label>
            <input value={audience} onChange={(e) => setAudience(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
          </div>
          <div>
            <label className="block font-semibold mb-1">Tone</label>
            <input value={tone} onChange={(e) => setTone(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
          </div>
          <div>
            <label className="block font-semibold mb-1">Discount Offer</label>
            <input value={discountText} onChange={(e) => setDiscountText(e.target.value)} className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2" />
          </div>
        </div>

        <button
          type="submit"
          disabled={genMutation.isPending}
          className="inline-flex items-center gap-2 rounded-xl bg-[#6D5EF8] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#5B4AE6]"
        >
          <Sparkles className="h-4 w-4" />
          {genMutation.isPending ? "Generating Campaign..." : "Generate Campaign Draft"}
        </button>
      </form>

      {/* Active Campaign Editor & Promotional Template Preview */}
      {activeCamp && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5 space-y-3 text-xs">
            <div className="flex justify-between items-center">
              <h2 className="font-display text-base font-bold">Edit & Save Draft</h2>
              <span className="rounded-full bg-[#EFEFFD] px-2.5 py-0.5 font-semibold text-[#6D5EF8] uppercase">
                {activeCamp.status}
              </span>
            </div>
            <div>
              <label className="block font-semibold mb-1">Headline</label>
              <input
                value={activeCamp.headline}
                onChange={(e) => setActiveCamp({ ...activeCamp, headline: e.target.value })}
                className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">Short Description</label>
              <textarea
                rows={2}
                value={activeCamp.short_description}
                onChange={(e) => setActiveCamp({ ...activeCamp, short_description: e.target.value })}
                className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold mb-1">WhatsApp Message</label>
              <textarea
                rows={2}
                value={activeCamp.whatsapp_message}
                onChange={(e) => setActiveCamp({ ...activeCamp, whatsapp_message: e.target.value })}
                className="w-full rounded-xl border border-[#E5E7EB] px-3 py-2"
              />
            </div>
            <div className="flex flex-wrap gap-2 pt-2">
              <button
                type="button"
                onClick={() =>
                  updateMutation.mutate({
                    id: activeCamp.id,
                    payload: {
                      headline: activeCamp.headline,
                      short_description: activeCamp.short_description,
                      whatsapp_message: activeCamp.whatsapp_message,
                      status: "saved",
                    },
                  })
                }
                className="rounded-xl bg-[#16A394] px-4 py-2 font-semibold text-white"
              >
                Save Draft
              </button>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(
                    `${activeCamp.headline}\n\n${activeCamp.short_description}\n\n${activeCamp.whatsapp_message}\n\n${(activeCamp.hashtags || []).join(" ")}`
                  );
                  setCopiedMsg("Copied campaign text to clipboard!");
                  setTimeout(() => setCopiedMsg(null), 2000);
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] px-4 py-2 font-semibold"
              >
                <Copy className="h-3.5 w-3.5" /> Copy Campaign
              </button>
              <button
                type="button"
                onClick={() =>
                  updateMutation.mutate({
                    id: activeCamp.id,
                    payload: { status: "published_manual" },
                  })
                }
                className="rounded-xl bg-[#171717] px-4 py-2 font-semibold text-white"
              >
                Mark Published
              </button>
            </div>
            {copiedMsg && <div className="text-[#16A394] font-semibold">{copiedMsg}</div>}
          </div>

          {/* Template Preview Card (real product image + overlay text) */}
          <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
            <h2 className="font-display text-base font-bold mb-3">Promotional Card Template</h2>
            <div className="relative aspect-[4/3] overflow-hidden rounded-2xl bg-[#171717]">
              <img src={activeCamp.image_url} alt={activeCamp.headline} className="h-full w-full object-cover opacity-80" />
              <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent p-5 flex flex-col justify-end text-white">
                {activeCamp.discount_text && (
                  <span className="self-start rounded-full bg-[#6D5EF8] px-3 py-1 text-[11px] font-bold mb-2">
                    {activeCamp.discount_text}
                  </span>
                )}
                <div className="font-display text-xl font-bold">{activeCamp.headline}</div>
                <p className="text-xs text-white/85 mt-1">{activeCamp.short_description}</p>
                <div className="mt-3 text-[11px] font-semibold text-[#C4B5FD]">
                  {(activeCamp.hashtags || []).join(" ")}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Campaign Library */}
      {campaigns.length > 0 && (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
          <h2 className="font-display text-sm font-bold mb-3">Saved Campaign Library</h2>
          <div className="divide-y divide-[#E5E7EB] text-xs">
            {campaigns.map((c) => (
              <div key={c.id} className="py-2.5 flex items-center justify-between gap-3">
                <div>
                  <span className="font-semibold">{c.headline}</span>
                  <span className="ml-2 text-[#6B7280]">({c.campaign_type} • {c.language.toUpperCase()})</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="rounded-full bg-[#F7F7F5] px-2.5 py-0.5 text-[10px] font-semibold uppercase">{c.status}</span>
                  <button type="button" onClick={() => setActiveCamp(c)} className="text-[#6D5EF8] font-semibold hover:underline">
                    Open
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
