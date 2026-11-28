import React, { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bot, Mic, MicOff, Send, Sparkles, Volume2, VolumeX, X, ArrowRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { apiRequest } from "@/services/api";

type CopilotState = "idle" | "listening" | "transcribing" | "thinking" | "responding" | "speaking";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  language: string;
  dataCards?: any[];
  suggestedRoute?: string | null;
  ttsNote?: string;
}

const SUGGESTED_PROMPTS: Record<string, string[]> = {
  en: [
    "Which products should I restock next week?",
    "Which are my top five selling products?",
    "Which products have high return rates?",
    "What will sell next week?",
  ],
  hi: [
    "मुझे अगले हफ्ते कौन से उत्पाद रीस्टॉक करने चाहिए?",
    "मेरे सबसे ज्यादा बिकने वाले उत्पाद कौन से हैं?",
    "किन उत्पादों का रिटर्न रेट ज्यादा है?",
  ],
  kn: [
    "ಮುಂದಿನ ವಾರ ನಾನು ಯಾವ ಉತ್ಪನ್ನಗಳನ್ನು ಮರುಪೂರಣ ಮಾಡಬೇಕು?",
    "ನನ್ನ ಅತ್ಯುತ್ತಮ ಮಾರಾಟವಾಗುವ ಉತ್ಪನ್ನಗಳು ಯಾವುವು?",
    "ಯಾವ ಉತ್ಪನ್ನಗಳಿಗೆ ರಿಟರ್ನ್ ದರ ಹೆಚ್ಚಾಗಿದೆ?",
  ],
};

export function CopilotWidget({ fullPage = false }: { fullPage?: boolean }) {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(fullPage);
  const [state, setState] = useState<CopilotState>("idle");
  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Hello! I'm StockMind Copilot. Ask me about top products, 7-day demand forecasts, return rates, or return-aware restocking in English, Hindi, or Kannada.",
      language: "en",
    },
  ]);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);

  const lang = (["en", "hi", "kn"].includes(i18n.language) ? i18n.language : "en") as "en" | "hi" | "kn";

  const speakText = (text: string, targetLang: string): string | undefined => {
    if (!voiceEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) {
      return undefined;
    }
    try {
      window.speechSynthesis.cancel();
      const voices = window.speechSynthesis.getVoices();
      const langPrefix = targetLang === "hi" ? "hi" : targetLang === "kn" ? "kn" : "en";
      const matchingVoice = voices.find((v) => v.lang.toLowerCase().startsWith(langPrefix));
      if (!matchingVoice && targetLang !== "en") {
        return `Audio playback unavailable: no ${targetLang.toUpperCase()} voice installed in browser.`;
      }
      const utter = new SpeechSynthesisUtterance(text);
      if (matchingVoice) utter.voice = matchingVoice;
      utter.lang = targetLang === "hi" ? "hi-IN" : targetLang === "kn" ? "kn-IN" : "en-IN";
      utter.onstart = () => setState("speaking");
      utter.onend = () => setState("idle");
      utter.onerror = () => setState("idle");
      window.speechSynthesis.speak(utter);
      return undefined;
    } catch {
      return "Audio playback unavailable in this browser.";
    }
  };

  const sendMessage = async (textToSend: string, isVoice = false) => {
    const trimmed = textToSend.trim();
    if (!trimmed) return;
    setError(null);
    setInput("");

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: isVoice ? `🎙️ "${trimmed}"` : trimmed,
      language: lang,
    };
    setMessages((prev) => [...prev, userMsg]);
    setState("thinking");

    try {
      const res = await apiRequest<{
        conversation_id: number;
        reply: string;
        language: string;
        data_cards: any[];
        suggested_route?: string | null;
      }>("/copilot/chat", {
        method: "POST",
        body: JSON.stringify({
          message: trimmed,
          language: lang,
          conversation_id: conversationId,
        }),
      });
      setConversationId(res.conversation_id);
      setState("responding");
      const ttsNote = speakText(res.reply, res.language);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          language: res.language,
          dataCards: res.data_cards,
          suggestedRoute: res.suggested_route,
          ttsNote,
        },
      ]);
      if (!voiceEnabled || ttsNote) {
        setState("idle");
      }
    } catch (err: any) {
      setError(err.message || "Failed to reach StockMind Copilot");
      setState("idle");
    }
  };

  const toggleRecording = async () => {
    setError(null);
    if (state === "listening" && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        setState("transcribing");
        const mime = recorder.mimeType || "audio/webm";
        const blob = new Blob(chunksRef.current, { type: mime });
        if (blob.size < 1000) {
          setError("Recording was too short or silent. Hold/speak for at least 1 second.");
          setState("idle");
          return;
        }
        const form = new FormData();
        form.append("audio", blob, "voice.webm");
        form.append("language", lang);
        try {
          const tr = await apiRequest<{ status: string; transcript: string; message: string }>(
            "/copilot/transcribe",
            { method: "POST", body: form }
          );
          if (tr.status === "ok" && tr.transcript) {
            await sendMessage(tr.transcript, true);
          } else {
            setError(tr.message || "Voice transcription unavailable; please type your question.");
            setState("idle");
          }
        } catch (err: any) {
          setError(err.message || "Transcription request failed");
          setState("idle");
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setState("listening");
    } catch (err: any) {
      const name = err?.name || "";
      if (name === "NotAllowedError" || name === "PermissionDeniedError") {
        setError("Microphone permission denied. Please allow mic access in your browser site settings.");
      } else if (name === "NotFoundError") {
        setError("No microphone device found. Connect a microphone or type your question.");
      } else {
        setError("Microphone unavailable. Please check permissions or type your question.");
      }
      setState("idle");
    }
  };

  const orbStatusLabel =
    state === "listening"
      ? t("recording")
      : state === "transcribing"
      ? "Transcribing..."
      : state === "thinking"
      ? t("thinking")
      : state === "speaking"
      ? t("speaking")
      : t("copilotTagline");

  const panelContent = (
    <div
      className={`flex flex-col bg-white border border-[#E5E7EB] shadow-2xl overflow-hidden ${
        fullPage ? "h-[calc(100vh-140px)] rounded-2xl" : "w-[380px] sm:w-[420px] h-[560px] rounded-2xl"
      }`}
    >
      {/* Header with Original StockMind Geometric Orb */}
      <div className="flex items-center justify-between border-b border-[#E5E7EB] bg-gradient-to-r from-[#6D5EF8] to-[#16A394] px-4 py-3 text-white">
        <div className="flex items-center gap-3">
          <div
            className={`relative flex h-10 w-10 items-center justify-center rounded-full bg-white/20 backdrop-blur ${
              state !== "idle" ? "copilot-orb-pulse" : ""
            }`}
          >
            <Sparkles className="h-5 w-5 text-white" />
            <span
              className={`absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-white ${
                state === "listening"
                  ? "bg-amber-400"
                  : state === "thinking" || state === "transcribing"
                  ? "bg-sky-300"
                  : state === "speaking"
                  ? "bg-emerald-300"
                  : "bg-emerald-400"
              }`}
            />
          </div>
          <div>
            <div className="font-display text-sm font-bold">{t("copilotTitle")}</div>
            <div className="text-[11px] text-white/85">{orbStatusLabel}</div>
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <div className="flex items-center rounded-full bg-white/15 p-0.5 text-[10px] font-semibold">
            {(["en", "hi", "kn"] as const).map((code) => (
              <button
                key={code}
                type="button"
                onClick={() => {
                  i18n.changeLanguage(code);
                  localStorage.setItem("sm_lang", code);
                }}
                className={`rounded-full px-1.5 py-0.5 transition ${
                  lang === code ? "bg-white text-[#6D5EF8]" : "text-white/85 hover:text-white"
                }`}
              >
                {code === "en" ? "EN" : code === "hi" ? "हिं" : "ಕ"}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={() => setVoiceEnabled((v) => !v)}
            className="rounded-lg p-1.5 hover:bg-white/15 transition"
            title={voiceEnabled ? "Mute TTS" : "Enable TTS"}
          >
            {voiceEnabled ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
          </button>
          {!fullPage && (
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="rounded-lg p-1.5 hover:bg-white/15 transition"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#F7F7F5]">
        {messages.map((m) => (
          <div key={m.id} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
                m.role === "user"
                  ? "bg-[#6D5EF8] text-white rounded-br-sm"
                  : "bg-white text-[#171717] border border-[#E5E7EB] rounded-bl-sm shadow-xs"
              }`}
            >
              {m.id === "welcome" ? t("copilotWelcome") : m.content}
              {m.ttsNote && (
                <p className="mt-1.5 text-[11px] text-[#D97706] border-t border-[#E5E7EB] pt-1">{m.ttsNote}</p>
              )}
              {m.suggestedRoute && (
                <button
                  type="button"
                  onClick={() => navigate(m.suggestedRoute!)}
                  className="mt-2 inline-flex items-center gap-1 rounded-lg bg-[#EFEFFD] px-2.5 py-1 text-xs font-semibold text-[#6D5EF8] hover:bg-[#6D5EF8] hover:text-white transition"
                >
                  Open {m.suggestedRoute} <ArrowRight className="h-3 w-3" />
                </button>
              )}
            </div>
          </div>
        ))}
        {error && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-[#DC2626]">{error}</div>
        )}
      </div>

      {/* Suggested prompts */}
      <div className="border-t border-[#E5E7EB] bg-white px-3 py-2.5 flex gap-1.5 overflow-x-auto shrink-0">
        {(SUGGESTED_PROMPTS[lang] || SUGGESTED_PROMPTS.en).map((p) => (
          <button
            key={p}
            type="button"
            onClick={() => sendMessage(p)}
            className="shrink-0 rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-2.5 py-1 text-[11px] text-[#171717] hover:border-[#6D5EF8] hover:text-[#6D5EF8] transition"
          >
            {p}
          </button>
        ))}
      </div>

      {/* Input & Push-to-Talk */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input);
        }}
        className="flex items-center gap-2 border-t border-[#E5E7EB] bg-white p-3"
      >
        <button
          type="button"
          onClick={toggleRecording}
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition ${
            state === "listening"
              ? "bg-[#DC2626] text-white animate-pulse"
              : "bg-[#EFEFFD] text-[#6D5EF8] hover:bg-[#6D5EF8] hover:text-white"
          }`}
          title={t("listenPrompt")}
        >
          {state === "listening" ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={t("askPlaceholder")}
          className="flex-1 rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-2 text-xs outline-none focus:border-[#6D5EF8] focus:bg-white"
        />
        <button
          type="submit"
          disabled={state === "thinking"}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#6D5EF8] text-white hover:bg-[#5B4AE6] disabled:opacity-50 transition"
        >
          <Send className="h-4 w-4" />
        </button>
      </form>
    </div>
  );

  if (fullPage) return panelContent;

  return (
    <div className="fixed bottom-5 right-5 z-50">
      {open ? (
        panelContent
      ) : (
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Open StockMind Copilot"
          className="copilot-orb-pulse flex items-center gap-2 rounded-full bg-gradient-to-r from-[#6D5EF8] to-[#16A394] px-4 py-3 text-white shadow-xl hover:scale-105 transition"
        >
          <Bot className="h-5 w-5" />
          <Mic className="h-4 w-4 opacity-90" />
          <span className="font-display text-sm font-semibold">{t("copilotTitle")}</span>
        </button>
      )}
    </div>
  );
}
