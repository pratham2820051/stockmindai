import React, { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bookmark,
  Bot,
  Copy,
  Edit3,
  FolderOpen,
  Maximize2,
  Mic,
  MicOff,
  Minimize2,
  Send,
  Sparkles,
  Trash2,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useTranslation } from "react-i18next";
import { apiRequest } from "@/services/api";
import {
  DashboardExportMenu,
  DashboardFiltersBar,
  DynamicDashboardRenderer,
} from "@/features/copilot/DynamicDashboardRenderer";
import {
  DashboardFilters,
  DashboardSpec,
  SavedDashboardItem,
} from "@/features/copilot/dashboardSchema";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  mode?: string;
  tools?: string[];
  suggestedQuestions?: string[];
}

const STARTER_PROMPTS: Record<string, string[]> = {
  en: [
    "Show my sales for the last 30 days.",
    "Compare this week's sales with last week.",
    "Show top 10 best-selling products and their revenue.",
    "Which products should I restock next week?",
    "Create a dashboard showing returns, inventory and forecast demand.",
    "Build an executive dashboard for my store.",
  ],
  hi: [
    "पिछले 30 दिनों की बिक्री दिखाएं।",
    "अगले हफ्ते कौन से उत्पाद रीस्टॉक करने चाहिए?",
    "मेरे स्टोर का एग्जीक्यूटिव डैशबोर्ड बनाएं।",
  ],
  kn: [
    "ಕಳೆದ 30 ದಿನಗಳ ಮಾರಾಟವನ್ನು ತೋರಿಸಿ.",
    "ಮುಂದಿನ ವಾರ ಯಾವ ಉತ್ಪನ್ನಗಳನ್ನು ಮರುಪೂರಣ ಮಾಡಬೇಕು?",
    "ನನ್ನ ಅಂಗಡಿಗೆ ಎಕ್ಸಿಕ್ಯೂಟಿವ್ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್ ನಿರ್ಮಿಸಿ.",
  ],
};

export function SellerCopilotPage() {
  const { i18n } = useTranslation();
  const qc = useQueryClient();
  const lang = (["en", "hi", "kn"].includes(i18n.language) ? i18n.language : "en") as "en" | "hi" | "kn";

  const [input, setInput] = useState("");
  const [conversationId, setConversationId] = useState<number | null>(null);
  const [voiceEnabled, setVoiceEnabled] = useState(false);
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [hydrating, setHydrating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [maximized, setMaximized] = useState(false);
  const [showSavedDrawer, setShowSavedDrawer] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [showSaveBox, setShowSaveBox] = useState(false);

  const [activeSpec, setActiveSpec] = useState<DashboardSpec | null>(null);
  const [activeDatasets, setActiveDatasets] = useState<Record<string, any>>({});
  const [activeSavedId, setActiveSavedId] = useState<number | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Welcome to StockMind AI BI Workspace. Ask any business question or request a dashboard—I will query live store data and build interactive charts, KPIs, and tables.",
      suggestedQuestions: STARTER_PROMPTS.en.slice(0, 3),
    },
  ]);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<BlobPart[]>([]);

  const { data: savedDashboards = [] } = useQuery<SavedDashboardItem[]>({
    queryKey: ["saved-dashboards"],
    queryFn: () => apiRequest("/copilot/dashboards"),
  });

  const speakText = (text: string, targetLang: string) => {
    if (!voiceEnabled || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = targetLang === "hi" ? "hi-IN" : targetLang === "kn" ? "kn-IN" : "en-IN";
      window.speechSynthesis.speak(utter);
    } catch {
      // Ignore browser TTS errors
    }
  };

  const sendPrompt = async (promptText: string, isVoice = false) => {
    const trimmed = promptText.trim();
    if (!trimmed || thinking) return;
    setError(null);
    setInput("");
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: "user", content: isVoice ? `🎙️ "${trimmed}"` : trimmed },
    ]);
    setThinking(true);

    try {
      const res = await apiRequest<{
        conversation_id: number;
        reply: string;
        language: string;
        mode: string;
        intent: string;
        dashboard_spec: DashboardSpec | null;
        datasets: Record<string, any>;
        tool_calls: Array<{ tool: string }>;
      }>("/copilot/dashboard-chat", {
        method: "POST",
        body: JSON.stringify({
          message: trimmed,
          language: lang,
          conversation_id: conversationId,
          current_dashboard: activeSpec,
        }),
      });

      setConversationId(res.conversation_id);
      if (res.dashboard_spec) {
        setActiveSpec(res.dashboard_spec);
        setActiveDatasets(res.datasets || {});
        setActiveSavedId(null);
      }

      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          mode: res.mode,
          tools: (res.tool_calls || []).map((t) => t.tool),
          suggestedQuestions: res.dashboard_spec?.suggested_questions || [],
        },
      ]);
      speakText(res.reply, res.language || lang);
    } catch (err: any) {
      setError(err.message || "Failed to generate dashboard");
    } finally {
      setThinking(false);
    }
  };

  const handleHydrateFilters = async (nextRange: DashboardFilters["date_range"]) => {
    if (!activeSpec) return;
    setHydrating(true);
    setError(null);
    try {
      const nextFilters: DashboardFilters = { ...activeSpec.filters, date_range: nextRange };
      const res = await apiRequest<{ spec: DashboardSpec; datasets: Record<string, any> }>(
        "/copilot/dashboards/hydrate",
        {
          method: "POST",
          body: JSON.stringify({ spec: activeSpec, filters: nextFilters }),
        }
      );
      setActiveSpec(res.spec);
      setActiveDatasets(res.datasets);
    } catch (err: any) {
      setError(err.message || "Failed to refresh dashboard data");
    } finally {
      setHydrating(false);
    }
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!activeSpec) throw new Error("No active dashboard to save");
      return apiRequest<SavedDashboardItem>("/copilot/dashboards", {
        method: "POST",
        body: JSON.stringify({
          name: saveName.trim() || activeSpec.title,
          description: activeSpec.description,
          spec: activeSpec,
          conversation_id: conversationId,
        }),
      });
    },
    onSuccess: (saved) => {
      setActiveSavedId(saved.id);
      setShowSaveBox(false);
      setSaveName("");
      qc.invalidateQueries({ queryKey: ["saved-dashboards"] });
    },
    onError: (err: any) => setError(err.message),
  });

  const openSavedDashboard = async (id: number) => {
    setHydrating(true);
    setError(null);
    try {
      const res = await apiRequest<
        SavedDashboardItem & { hydrated: { spec: DashboardSpec; datasets: Record<string, any> } }
      >(`/copilot/dashboards/${id}`);
      setActiveSpec(res.hydrated.spec);
      setActiveDatasets(res.hydrated.datasets);
      setActiveSavedId(res.id);
      setShowSavedDrawer(false);
    } catch (err: any) {
      setError(err.message || "Failed to open saved dashboard");
    } finally {
      setHydrating(false);
    }
  };

  const duplicateMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/copilot/dashboards/${id}/duplicate`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved-dashboards"] }),
  });

  const renameMutation = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) =>
      apiRequest(`/copilot/dashboards/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["saved-dashboards"] }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => apiRequest(`/copilot/dashboards/${id}`, { method: "DELETE" }),
    onSuccess: (_data, id) => {
      if (activeSavedId === id) setActiveSavedId(null);
      qc.invalidateQueries({ queryKey: ["saved-dashboards"] });
    },
  });

  const toggleRecording = async () => {
    setError(null);
    if (recording && mediaRecorderRef.current) {
      mediaRecorderRef.current.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (blob.size < 1000) {
          setError("Recording too short. Speak for at least 1 second.");
          return;
        }
        setTranscribing(true);
        try {
          const form = new FormData();
          form.append("audio", blob, "voice.webm");
          form.append("language", lang);
          const tr = await apiRequest<{ status: string; transcript: string; message: string }>(
            "/copilot/transcribe",
            { method: "POST", body: form }
          );
          if (tr.status === "ok" && tr.transcript) {
            await sendPrompt(tr.transcript, true);
          } else {
            setError(tr.message || "Voice transcription unavailable.");
          }
        } catch (err: any) {
          setError(err.message || "Transcription failed");
        } finally {
          setTranscribing(false);
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      setError("Microphone access unavailable.");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold">StockMind AI BI Workspace</h1>
          <p className="text-xs text-[#6B7280] mt-0.5">
            Ask any business question in English, Hindi, or Kannada to dynamically generate & refine live dashboards
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowSavedDrawer((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-semibold text-[#171717] hover:border-[#6D5EF8] transition"
          >
            <FolderOpen className="h-3.5 w-3.5 text-[#6D5EF8]" />
            Saved Dashboards ({savedDashboards.length})
          </button>
        </div>
      </div>

      {showSavedDrawer && (
        <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-sm font-bold">Saved Dashboards</h2>
            <button
              type="button"
              onClick={() => setShowSavedDrawer(false)}
              className="text-xs text-[#6B7280] hover:text-[#171717]"
            >
              Close
            </button>
          </div>
          {savedDashboards.length === 0 ? (
            <p className="text-xs text-[#6B7280]">No saved dashboards yet. Generate a dashboard and click Save.</p>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {savedDashboards.map((d) => (
                <div
                  key={d.id}
                  className={`rounded-xl border p-3 text-xs space-y-2 ${
                    activeSavedId === d.id ? "border-[#6D5EF8] bg-[#EFEFFD]/40" : "border-[#E5E7EB] bg-[#F7F7F5]"
                  }`}
                >
                  <div className="font-semibold text-[#171717] truncate">{d.name}</div>
                  <div className="text-[11px] text-[#6B7280] line-clamp-1">{d.description || "Custom AI Dashboard"}</div>
                  <div className="flex items-center gap-1.5 pt-1">
                    <button
                      type="button"
                      onClick={() => openSavedDashboard(d.id)}
                      className="rounded-lg bg-[#6D5EF8] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#5B4AE6]"
                    >
                      Open
                    </button>
                    <button
                      type="button"
                      onClick={() => duplicateMutation.mutate(d.id)}
                      className="rounded-lg border border-[#E5E7EB] bg-white p-1 text-[#6B7280] hover:text-[#171717]"
                      title="Duplicate"
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        const nextName = window.prompt("Rename dashboard:", d.name);
                        if (nextName && nextName.trim()) renameMutation.mutate({ id: d.id, name: nextName.trim() });
                      }}
                      className="rounded-lg border border-[#E5E7EB] bg-white p-1 text-[#6B7280] hover:text-[#171717]"
                      title="Rename"
                    >
                      <Edit3 className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => deleteMutation.mutate(d.id)}
                      className="rounded-lg border border-[#E5E7EB] bg-white p-1 text-[#DC2626] hover:bg-red-50"
                      title="Delete"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Two-Column Workspace: Left Chat, Right Dynamic Dashboard */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* Left Column: AI Chat */}
        {!maximized && (
          <div className="lg:col-span-4 flex flex-col rounded-2xl border border-[#E5E7EB] bg-white shadow-sm overflow-hidden h-[560px] lg:h-[calc(100vh-170px)]">
            <div className="flex items-center justify-between border-b border-[#E5E7EB] bg-gradient-to-r from-[#6D5EF8] to-[#16A394] px-4 py-3 text-white">
              <div className="flex items-center gap-2.5">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-white/20">
                  <Bot className="h-4 w-4" />
                </div>
                <div>
                  <div className="font-display text-sm font-bold">Dashboard Copilot</div>
                  <div className="text-[11px] text-white/85">
                    {recording ? "Listening..." : transcribing ? "Transcribing..." : thinking ? "Building dashboard..." : "Ready"}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <div className="flex items-center rounded-full bg-white/15 p-0.5 text-[10px] font-semibold">
                  {(["en", "hi", "kn"] as const).map((code) => (
                    <button
                      key={code}
                      type="button"
                      onClick={() => i18n.changeLanguage(code)}
                      className={`rounded-full px-2 py-0.5 uppercase transition ${
                        lang === code ? "bg-white text-[#6D5EF8]" : "text-white/85 hover:text-white"
                      }`}
                    >
                      {code}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => setVoiceEnabled((v) => !v)}
                  className="rounded-full p-1 hover:bg-white/15"
                  title={voiceEnabled ? "Mute voice" : "Enable voice"}
                >
                  {voiceEnabled ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto p-3.5 space-y-3 bg-[#F7F7F5]/60">
              {messages.map((m) => (
                <div key={m.id} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
                  <div
                    className={`max-w-[92%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed ${
                      m.role === "user"
                        ? "bg-[#6D5EF8] text-white rounded-br-sm"
                        : "bg-white border border-[#E5E7EB] text-[#171717] rounded-bl-sm shadow-xs"
                    }`}
                  >
                    <div>{m.content}</div>
                    {m.tools && m.tools.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {m.tools.map((tName, i) => (
                          <span
                            key={i}
                            className="rounded-full bg-[#EFEFFD] px-2 py-0.5 text-[10px] font-semibold text-[#6D5EF8]"
                          >
                            {tName}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  {m.suggestedQuestions && m.suggestedQuestions.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {m.suggestedQuestions.map((sq) => (
                        <button
                          key={sq}
                          type="button"
                          onClick={() => sendPrompt(sq)}
                          className="rounded-full border border-[#E5E7EB] bg-white px-2.5 py-1 text-[11px] text-[#6D5EF8] hover:border-[#6D5EF8] transition text-left"
                        >
                          {sq}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {thinking && (
                <div className="text-xs text-[#6B7280] animate-pulse px-1">
                  Querying store data & generating dashboard...
                </div>
              )}
              {error && (
                <div className="rounded-xl bg-red-50 border border-red-200 px-3 py-2 text-xs text-[#DC2626]">
                  {error}
                </div>
              )}
            </div>

            {/* Quick Prompt Chips */}
            <div className="border-t border-[#E5E7EB] bg-white px-3 py-2 flex gap-1.5 overflow-x-auto">
              {(STARTER_PROMPTS[lang] || STARTER_PROMPTS.en).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => sendPrompt(p)}
                  className="shrink-0 rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-2.5 py-1 text-[11px] font-medium text-[#171717] hover:border-[#6D5EF8] hover:text-[#6D5EF8] transition"
                >
                  {p}
                </button>
              ))}
            </div>

            {/* Input Bar */}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendPrompt(input);
              }}
              className="border-t border-[#E5E7EB] bg-white p-3 flex items-center gap-2"
            >
              <button
                type="button"
                onClick={toggleRecording}
                disabled={transcribing}
                className={`rounded-xl p-2 transition ${
                  recording ? "bg-red-100 text-[#DC2626]" : "bg-[#F7F7F5] text-[#6B7280] hover:text-[#6D5EF8]"
                }`}
                title="Voice input"
              >
                {recording ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              </button>
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask for a dashboard or follow-up edit..."
                className="flex-1 rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-2 text-xs outline-none focus:border-[#6D5EF8] focus:bg-white"
              />
              <button
                type="submit"
                disabled={!input.trim() || thinking}
                className="rounded-xl bg-[#6D5EF8] p-2 text-white hover:bg-[#5B4AE6] disabled:opacity-50 transition"
                aria-label="Send"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>
        )}

        {/* Right Column: Dynamic Dashboard Canvas */}
        <div className={`${maximized ? "lg:col-span-12" : "lg:col-span-8"} space-y-4`}>
          {!activeSpec ? (
            <div className="rounded-2xl border border-dashed border-[#E5E7EB] bg-white p-10 text-center space-y-4">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#EFEFFD] text-[#6D5EF8]">
                <Sparkles className="h-6 w-6" />
              </div>
              <div>
                <h2 className="font-display text-lg font-bold text-[#171717]">
                  Your Dynamic BI Dashboard Appears Here
                </h2>
                <p className="text-xs text-[#6B7280] max-w-md mx-auto mt-1">
                  Ask the Copilot on the left to build a sales, inventory, return, forecast, or executive dashboard—or pick a quick template below.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2">
                {STARTER_PROMPTS.en.slice(0, 4).map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendPrompt(q)}
                    className="rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-3.5 py-1.5 text-xs font-medium text-[#171717] hover:border-[#6D5EF8] hover:text-[#6D5EF8] transition"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Dashboard Header & Controls */}
              <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="font-display text-lg font-bold text-[#171717]">{activeSpec.title}</h2>
                  {activeSpec.description && (
                    <p className="text-xs text-[#6B7280] mt-0.5">{activeSpec.description}</p>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <DashboardFiltersBar
                    filters={activeSpec.filters}
                    loading={hydrating}
                    onChangeDateRange={handleHydrateFilters}
                    onRefresh={() => handleHydrateFilters(activeSpec.filters.date_range)}
                  />
                  <DashboardExportMenu spec={activeSpec} datasets={activeDatasets} />
                  <button
                    type="button"
                    onClick={() => {
                      setSaveName(activeSpec.title);
                      setShowSaveBox((v) => !v);
                    }}
                    className="inline-flex items-center gap-1 rounded-xl bg-[#6D5EF8] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#5B4AE6] transition"
                  >
                    <Bookmark className="h-3.5 w-3.5" />
                    Save
                  </button>
                  <button
                    type="button"
                    onClick={() => setMaximized((m) => !m)}
                    className="rounded-xl border border-[#E5E7EB] bg-white p-1.5 text-[#6B7280] hover:text-[#171717]"
                    title={maximized ? "Restore split view" : "Maximize dashboard"}
                  >
                    {maximized ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              {showSaveBox && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    saveMutation.mutate();
                  }}
                  className="rounded-2xl border border-[#6D5EF8]/30 bg-[#EFEFFD]/40 p-3 flex flex-wrap items-center gap-2"
                >
                  <input
                    type="text"
                    value={saveName}
                    onChange={(e) => setSaveName(e.target.value)}
                    placeholder="Dashboard name..."
                    className="flex-1 min-w-[200px] rounded-xl border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs outline-none focus:border-[#6D5EF8]"
                  />
                  <button
                    type="submit"
                    disabled={saveMutation.isPending}
                    className="rounded-xl bg-[#6D5EF8] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#5B4AE6]"
                  >
                    {saveMutation.isPending ? "Saving..." : "Confirm Save"}
                  </button>
                </form>
              )}

              <DynamicDashboardRenderer
                spec={activeSpec}
                datasets={activeDatasets}
                loading={hydrating || thinking}
              />
            </div>
          )}
        </div>
      </div>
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
            Configure <code>GROQ_API_KEY</code> (Whisper STT + GPT-OSS 120B) in <code>.env</code>. Without external keys,
            StockMind Copilot runs in deterministic grounded local-router mode using your real PostgreSQL store data.
          </p>
        </div>
      </div>
    </div>
  );
}
