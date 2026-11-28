import { CopilotWidget } from "@/features/copilot/CopilotWidget";

export function SellerCopilotPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="font-display text-2xl font-bold">StockMind Copilot</h1>
        <p className="text-xs text-[#6B7280] mt-1">
          Multilingual (English, Hindi, Kannada) voice & text AI assistant grounded in real store telemetry
        </p>
      </div>
      <CopilotWidget fullPage />
    </div>
  );
}

export function SellerSettingsPage() {
  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold">Store & AI Settings</h1>
        <p className="text-xs text-[#6B7280] mt-1">Single-seller store configuration & AI provider status</p>
      </div>
      <div className="rounded-2xl border border-[#E5E7EB] bg-white p-6 space-y-4 text-sm">
        <div>
          <div className="font-semibold">Store Mode</div>
          <p className="text-xs text-[#6B7280]">Single-Seller D2C Fashion & Lifestyle Store (INR ₹)</p>
        </div>
        <div>
          <div className="font-semibold">Voice & LLM Providers</div>
          <p className="text-xs text-[#6B7280]">
            Configure <code>GROQ_API_KEY</code> (Whisper STT + Llama tool calling) or <code>OPENAI_API_KEY</code> in{" "}
            <code>.env</code>. Without external keys, StockMind Copilot runs in deterministic grounded local-router mode
            using your real PostgreSQL store data.
          </p>
        </div>
      </div>
    </div>
  );
}
