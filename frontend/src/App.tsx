import { FormEvent, useEffect, useRef, useState } from "react";
import {
  BarChart3,
  Database,
  KeyRound,
  Send,
  Sparkles,
  Store,
} from "lucide-react";
import {
  fetchHealth,
  fetchStores,
  runToolPreview,
  streamChat,
} from "./api/chatClient";
import { MessageBubble } from "./components/MessageBubble";
import type {
  ChatMessage,
  DbMode,
  HealthResponse,
  StoreProfile,
} from "./types/chat";

const QUICK_DB_CHECKS: { preset: string; label: string }[] = [
  { preset: "today", label: "Today's Sales" },
  { preset: "this_month", label: "This Month (Daily)" },
  { preset: "last_month", label: "Last Month (Daily)" },
  { preset: "all_time", label: "All-Time Monthly Trend" },
  { preset: "top_products", label: "Top Products" },
  { preset: "low_stock", label: "Low Stock Alerts" },
];

const AI_PROMPT_SUGGESTIONS = [
  "How are sales today compared to yesterday?",
  "Show daily sales breakdown for this month",
  "Compare this month's revenue with last month",
  "Show all-time monthly trend and top 5 products",
  "Which products are out of stock or running low?",
];

export function App() {
  const [stores, setStores] = useState<StoreProfile[]>([]);
  const [selectedStoreId, setSelectedStoreId] = useState<number>(1);
  const [dbMode, setDbMode] = useState<DbMode>("postgres");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isBusy, setIsBusy] = useState(false);

  const threadEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    (async () => {
      try {
        const h = await fetchHealth();
        setHealth(h);
        setDbMode(h.db.default_mode);
        const list = await fetchStores(h.db.default_mode);
        setStores(list);
        if (list.length > 0) {
          setSelectedStoreId(list[0].id);
        }
      } catch (err) {
        console.error("Startup load error:", err);
      }
    })();
  }, []);

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const activeStore = stores.find((s) => s.id === selectedStoreId);
  const pgOk = health?.db.postgres?.ok;
  const pgrstOk = health?.db.postgrest?.ok;
  const llmReady = health?.llm.has_credentials ?? false;

  const handleQuickPreview = async (preset: string, label: string) => {
    if (isBusy) return;
    setIsBusy(true);

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: `Check live store data: ${label}`,
    };
    const botId = `a-${Date.now() + 1}`;
    setMessages((prev) => [
      ...prev,
      userMsg,
      {
        id: botId,
        role: "assistant",
        content: "",
        badge: `Live DB Tool (${dbMode.toUpperCase()})`,
        isStreaming: true,
      },
    ]);

    try {
      const res = await runToolPreview(selectedStoreId, preset, dbMode);
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? {
                ...m,
                content: res.summary_text,
                uiBlocks: res.ui_blocks,
                isStreaming: false,
              }
            : m
        )
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? {
                ...m,
                content: err instanceof Error ? err.message : "Failed querying database.",
                isStreaming: false,
                isError: true,
              }
            : m
        )
      );
    } finally {
      setIsBusy(false);
    }
  };

  const sendChatMessage = async (question: string) => {
    const trimmed = question.trim();
    if (!trimmed || isBusy) return;

    setIsBusy(true);
    setInput("");

    const history = messages
      .filter((m) => !m.isError && m.content)
      .slice(-10)
      .map((m) => ({ role: m.role, content: m.content }));

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    const botId = `a-${Date.now() + 1}`;

    setMessages((prev) => [
      ...prev,
      userMsg,
      {
        id: botId,
        role: "assistant",
        content: "",
        tools: [],
        uiBlocks: [],
        isStreaming: true,
      },
    ]);

    try {
      await streamChat(
        {
          storeId: selectedStoreId,
          message: trimmed,
          history,
          dbMode,
        },
        {
          onToolCall: (name) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? { ...m, tools: [...(m.tools ?? []), { name }] }
                  : m
              )
            );
          },
          onToolResult: (name, summary) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? {
                      ...m,
                      tools: (m.tools ?? []).map((t) =>
                        t.name === name && !t.summary ? { ...t, summary } : t
                      ),
                    }
                  : m
              )
            );
          },
          onUiBlock: (block) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? { ...m, uiBlocks: [...(m.uiBlocks ?? []), block] }
                  : m
              )
            );
          },
          onTextDelta: (delta) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId ? { ...m, content: m.content + delta } : m
              )
            );
          },
          onConfigRequired: (msg) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId ? { ...m, content: msg, isError: true } : m
              )
            );
          },
          onError: (msg) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId ? { ...m, content: msg, isError: true } : m
              )
            );
          },
          onDone: () => {
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, isStreaming: false } : m))
            );
          },
        }
      );
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botId
            ? {
                ...m,
                content: err instanceof Error ? err.message : "Streaming error.",
                isStreaming: false,
                isError: true,
              }
            : m
        )
      );
    } finally {
      setIsBusy(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendChatMessage(input);
  };

  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      {/* Header */}
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/20">
              <BarChart3 className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-sm font-semibold text-white">Store Analytics AI Chat</h1>
              <p className="text-xs text-slate-400">
                Python Agent + PostgREST / PostgreSQL RLS
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Store Selector */}
            <label className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs">
              <Store className="h-3.5 w-3.5 text-indigo-400" />
              <select
                value={selectedStoreId}
                onChange={(e) => setSelectedStoreId(Number(e.target.value))}
                className="bg-transparent text-slate-100 outline-none"
              >
                {stores.length > 0 ? (
                  stores.map((s) => (
                    <option key={s.id} value={s.id} className="bg-slate-900">
                      {s.name} ({s.currency} · {s.timezone})
                    </option>
                  ))
                ) : (
                  <option value={1} className="bg-slate-900">
                    Store #1
                  </option>
                )}
              </select>
            </label>

            {/* DB Adapter Toggle */}
            <label className="flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs">
              <Database className="h-3.5 w-3.5 text-emerald-400" />
              <select
                value={dbMode}
                onChange={(e) => setDbMode(e.target.value as DbMode)}
                className="bg-transparent text-slate-100 outline-none"
              >
                <option value="postgrest" className="bg-slate-900">
                  PostgREST API
                </option>
                <option value="postgres" className="bg-slate-900">
                  Direct PostgreSQL
                </option>
              </select>
            </label>

            {/* Status Badges */}
            <div className="flex items-center gap-1.5 text-[11px]">
              <span
                className={`rounded-full px-2.5 py-1 font-medium ${
                  pgOk ? "bg-emerald-500/15 text-emerald-400" : "bg-rose-500/15 text-rose-400"
                }`}
              >
                PG {pgOk ? "OK" : "Down"}
              </span>
              <span
                className={`rounded-full px-2.5 py-1 font-medium ${
                  pgrstOk
                    ? "bg-emerald-500/15 text-emerald-400"
                    : dbMode === "postgres"
                    ? "bg-slate-800 text-slate-400"
                    : "bg-rose-500/15 text-rose-400"
                }`}
              >
                PostgREST {pgrstOk ? "OK" : dbMode === "postgres" ? "Off" : "Down"}
              </span>
              <span
                className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 font-medium ${
                  llmReady
                    ? "bg-indigo-500/20 text-indigo-300"
                    : "bg-amber-500/15 text-amber-300"
                }`}
              >
                <KeyRound className="h-3 w-3" />
                {llmReady
                  ? `${health?.llm.provider} Ready`
                  : "API Key Pending"}
              </span>
            </div>
          </div>
        </div>

        {/* Direct DB Quick-Check Bar */}
        <div className="border-t border-slate-800/60 bg-slate-900/40">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-4 py-2">
            <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">
              Live DB Checks:
            </span>
            {QUICK_DB_CHECKS.map((item) => (
              <button
                key={item.preset}
                type="button"
                disabled={isBusy}
                onClick={() => void handleQuickPreview(item.preset, item.label)}
                className="rounded-lg border border-slate-700/80 bg-slate-900 px-2.5 py-1 text-xs text-slate-200 transition hover:border-indigo-500/60 hover:bg-slate-800 disabled:opacity-50"
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>
      </header>

      {/* Main Chat Thread */}
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-6">
        {messages.length === 0 ? (
          <div className="my-auto flex flex-col items-center text-center">
            <div className="mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-600/15 text-indigo-400 ring-1 ring-indigo-500/30">
              <Sparkles className="h-7 w-7" />
            </div>
            <h2 className="text-xl font-semibold text-white">
              Ask anything about {activeStore?.name ?? "your store"}
            </h2>
            <p className="mt-2 max-w-xl text-sm text-slate-400">
              {llmReady
                ? "Ask for daily, monthly, or all-time sales, top products, inventory alerts, or customer insights."
                : "Your AI API key isn't added to .env yet. You can click any Live DB Check button above right now to inspect real PostgreSQL and PostgREST data, charts, and tables."}
            </p>

            <div className="mt-6 flex max-w-2xl flex-wrap justify-center gap-2">
              {AI_PROMPT_SUGGESTIONS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={isBusy}
                  onClick={() => void sendChatMessage(prompt)}
                  className="rounded-xl border border-slate-800 bg-slate-900/80 px-3.5 py-2 text-xs text-slate-300 transition hover:border-indigo-500/60 hover:text-white"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-6">
            {messages.map((msg) => (
              <MessageBubble key={msg.id} msg={msg} />
            ))}
            <div ref={threadEndRef} />
          </div>
        )}
      </main>

      {/* Composer */}
      <footer className="sticky bottom-0 border-t border-slate-800/80 bg-slate-950/95 backdrop-blur">
        <form
          onSubmit={handleSubmit}
          className="mx-auto flex max-w-6xl items-center gap-2.5 px-4 py-3"
        >
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={
              llmReady
                ? `Ask about ${activeStore?.name ?? "your store"} (today, this month, all time, low stock)...`
                : "Add GEMINI_API_KEY / OPENAI_API_KEY in .env for AI chat, or use Live DB Checks above..."
            }
            className="flex-1 rounded-xl border border-slate-800 bg-slate-900 px-4 py-2.5 text-sm text-white placeholder-slate-500 outline-none transition focus:border-indigo-500"
          />
          <button
            type="submit"
            disabled={isBusy || !input.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Ask
          </button>
        </form>
      </footer>
    </div>
  );
}

export default App;
