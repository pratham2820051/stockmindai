import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { MessageCircle, Mic, MicOff, Send, ShoppingBag, Sparkles, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { apiRequest, formatINR } from "@/services/api";
import { useCart } from "@/hooks/useCart";

interface ShopMsg {
  id: string;
  role: "user" | "assistant";
  content: string;
  products?: any[];
}

const CUSTOMER_PROMPTS: Record<string, string[]> = {
  en: [
    "Show me kurtas under ₹1,500",
    "Recommend something for a birthday gift",
    "Where is my last order?",
  ],
  hi: [
    "₹1,500 से कम के कुर्ते दिखाएं",
    "जन्मदिन के उपहार के लिए कुछ सुझाएं",
    "मेरा आखिरी ऑर्डर कहाँ है?",
  ],
  kn: [
    "₹1,500 ಒಳಗಿನ ಕುರ್ತಾಗಳನ್ನು ತೋರಿಸಿ",
    "ಹುಟ್ಟುಹಬ್ಬದ ಉಡುಗೊರೆಗೆ ಏನಾದರೂ ಶಿಫಾರಸು ಮಾಡಿ",
    "ನನ್ನ ಕೊನೆಯ ಆರ್ಡರ್ ಎಲ್ಲಿದೆ?",
  ],
};

export function ShoppingAssistantWidget() {
  const { i18n } = useTranslation();
  const { addToCart } = useCart();
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [recording, setRecording] = useState(false);
  const [convId, setConvId] = useState<number | null>(null);
  const [addedId, setAddedId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ShopMsg[]>([
    {
      id: "shop-welcome",
      role: "assistant",
      content: "Hi! I'm StockMind Shopping Assistant. Ask me to find styles by budget, compare items, or check your order status.",
    },
  ]);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);
  const lang = (["en", "hi", "kn"].includes(i18n.language) ? i18n.language : "en") as "en" | "hi" | "kn";

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed) return;
    setInput("");
    setMessages((prev) => [...prev, { id: `u-${Date.now()}`, role: "user", content: trimmed }]);
    setLoading(true);
    try {
      const res = await apiRequest<{
        conversation_id: number;
        reply: string;
        suggested_products: any[];
      }>("/shopping-assistant/chat", {
        method: "POST",
        body: JSON.stringify({ message: trimmed, language: lang, conversation_id: convId }),
      });
      setConvId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          products: res.suggested_products,
        },
      ]);
    } catch (err: any) {
      setMessages((prev) => [
        ...prev,
        { id: `e-${Date.now()}`, role: "assistant", content: err.message || "Unable to reach assistant." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const toggleMic = async () => {
    if (recording && recorderRef.current) {
      recorderRef.current.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const rec = new MediaRecorder(stream);
      chunksRef.current = [];
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: rec.mimeType || "audio/webm" });
        const form = new FormData();
        form.append("audio", blob, "shop_voice.webm");
        form.append("language", lang);
        const tr = await apiRequest<{ status: string; transcript: string }>("/shopping-assistant/transcribe", {
          method: "POST",
          body: form,
        });
        if (tr.status === "ok" && tr.transcript) {
          await sendMessage(tr.transcript);
        }
      };
      recorderRef.current = rec;
      rec.start();
      setRecording(true);
    } catch {
      setRecording(false);
    }
  };

  return (
    <div className="fixed bottom-5 right-5 z-50">
      {open ? (
        <div className="flex flex-col w-[360px] sm:w-[400px] h-[520px] rounded-2xl border border-[#E5E7EB] bg-white shadow-2xl overflow-hidden">
          <div className="flex items-center justify-between bg-[#171717] px-4 py-3 text-white">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#C4B5FD]" />
              <div>
                <div className="font-display text-sm font-bold">StockMind Shopping Assistant</div>
                <div className="text-[10px] text-white/75">Customer Style & Order Helper</div>
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <div className="flex rounded-full bg-white/15 p-0.5 text-[10px] font-semibold">
                {(["en", "hi", "kn"] as const).map((code) => (
                  <button
                    key={code}
                    type="button"
                    onClick={() => {
                      i18n.changeLanguage(code);
                      localStorage.setItem("sm_lang", code);
                    }}
                    className={`rounded-full px-1.5 py-0.5 ${lang === code ? "bg-white text-[#171717]" : "text-white/80"}`}
                  >
                    {code === "en" ? "EN" : code === "hi" ? "हिं" : "ಕ"}
                  </button>
                ))}
              </div>
              <button type="button" onClick={() => setOpen(false)} className="p-1 hover:bg-white/15 rounded-lg">
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-[#F7F7F5]">
            {messages.map((m) => (
              <div key={m.id} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-[88%] rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                    m.role === "user"
                      ? "bg-[#6D5EF8] text-white rounded-br-sm"
                      : "bg-white text-[#171717] border border-[#E5E7EB] rounded-bl-sm"
                  }`}
                >
                  {m.content}
                </div>
                {m.products && m.products.length > 0 && (
                  <div className="mt-2 grid grid-cols-1 gap-2 w-full">
                    {m.products.map((p) => (
                      <div key={p.id} className="flex items-center gap-2.5 rounded-xl border border-[#E5E7EB] bg-white p-2 text-xs">
                        <img src={p.image_url} alt={p.name} className="h-12 w-10 rounded-lg object-cover bg-[#F7F7F5]" />
                        <div className="flex-1 min-w-0">
                          <Link to={`/products/${p.slug}`} className="font-semibold truncate block hover:text-[#6D5EF8]">
                            {p.name}
                          </Link>
                          <div className="text-[11px] font-bold text-[#6D5EF8] tabular-nums">{formatINR(p.price)}</div>
                        </div>
                        <button
                          type="button"
                          onClick={async () => {
                            await addToCart(p.id, p.default_variant_id ?? null, 1);
                            setAddedId(p.id);
                            setTimeout(() => setAddedId(null), 1500);
                          }}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#171717] px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-[#6D5EF8]"
                        >
                          <ShoppingBag className="h-3 w-3" />
                          {addedId === p.id ? "Added" : "Add to Cart"}
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <div className="border-t border-[#E5E7EB] bg-white px-3 py-2 flex gap-1.5 overflow-x-auto shrink-0">
            {(CUSTOMER_PROMPTS[lang] || CUSTOMER_PROMPTS.en).map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => sendMessage(p)}
                className="shrink-0 rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-2.5 py-1 text-[11px] hover:border-[#6D5EF8]"
              >
                {p}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-2 border-t border-[#E5E7EB] bg-white p-2.5"
          >
            <button
              type="button"
              onClick={toggleMic}
              aria-label="Shopping voice input"
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
                recording ? "bg-[#DC2626] text-white" : "bg-[#EFEFFD] text-[#6D5EF8]"
              }`}
            >
              {recording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            </button>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask for kurtas under ₹1,500..."
              className="flex-1 rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-1.5 text-xs outline-none focus:border-[#6D5EF8]"
            />
            <button
              type="submit"
              disabled={loading}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#6D5EF8] text-white"
            >
              <Send className="h-3.5 w-3.5" />
            </button>
          </form>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open StockMind Shopping Assistant"
          className="flex items-center gap-2 rounded-full bg-[#171717] px-4 py-3 text-white shadow-xl hover:bg-[#6D5EF8] transition"
        >
          <MessageCircle className="h-4 w-4" />
          <span className="font-display text-xs font-semibold">Shopping Assistant</span>
        </button>
      )}
    </div>
  );
}
