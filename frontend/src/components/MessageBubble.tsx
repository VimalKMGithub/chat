import { Bot, CheckCircle2, Database, Loader2, User } from "lucide-react";
import type { ChatMessage } from "../types/chat";
import { DataTable } from "./DataTable";
import { KpiCardGrid } from "./KpiCardGrid";
import { SalesChart } from "./SalesChart";

function renderFormattedText(text: string) {
  return text.split("\n").map((line, i) => {
    const parts = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
    return (
      <p key={i} className={i > 0 ? "mt-1.5" : ""}>
        {parts.map((part, j) => {
          if (part.startsWith("**") && part.endsWith("**")) {
            return (
              <strong key={j} className="font-semibold text-white">
                {part.slice(2, -2)}
              </strong>
            );
          }
          if (part.startsWith("`") && part.endsWith("`")) {
            return (
              <code
                key={j}
                className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-xs text-indigo-300"
              >
                {part.slice(1, -1)}
              </code>
            );
          }
          return <span key={j}>{part}</span>;
        })}
      </p>
    );
  });
}

export function MessageBubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === "user";

  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600/20 text-indigo-400 ring-1 ring-indigo-500/30">
          <Bot className="h-4 w-4" />
        </div>
      )}

      <div className={`max-w-4xl space-y-3 ${isUser ? "items-end" : "w-full"}`}>
        <div
          className={`rounded-2xl px-4 py-3 text-sm leading-relaxed ${
            isUser
              ? "bg-indigo-600 text-white"
              : msg.isError
              ? "border border-amber-500/40 bg-amber-950/30 text-amber-100"
              : "border border-slate-800 bg-slate-900/90 text-slate-200"
          }`}
        >
          {msg.badge && (
            <div className="mb-1.5 inline-flex items-center gap-1.5 rounded-full bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium text-indigo-300">
              <Database className="h-3 w-3" />
              {msg.badge}
            </div>
          )}

          {msg.tools && msg.tools.length > 0 && (
            <div className="mb-2.5 flex flex-wrap gap-1.5">
              {msg.tools.map((tool, idx) => (
                <span
                  key={`${tool.name}-${idx}`}
                  className="inline-flex items-center gap-1.5 rounded-md border border-slate-700/80 bg-slate-950/70 px-2 py-0.5 text-[11px] text-slate-300"
                >
                  {tool.summary ? (
                    <CheckCircle2 className="h-3 w-3 text-emerald-400" />
                  ) : (
                    <Loader2 className="h-3 w-3 animate-spin text-indigo-400" />
                  )}
                  <span className="font-mono">{tool.name}</span>
                </span>
              ))}
            </div>
          )}

          {msg.content ? (
            <div>{renderFormattedText(msg.content)}</div>
          ) : msg.isStreaming ? (
            <div className="flex items-center gap-2 text-slate-400">
              <Loader2 className="h-4 w-4 animate-spin" />
              <span>Querying store data...</span>
            </div>
          ) : null}
        </div>

        {msg.uiBlocks?.map((block, idx) => {
          if (block.type === "kpi_cards") {
            return <KpiCardGrid key={idx} block={block} />;
          }
          if (block.type === "chart") {
            return <SalesChart key={idx} block={block} />;
          }
          return <DataTable key={idx} block={block} />;
        })}
      </div>

      {isUser && (
        <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-slate-300 ring-1 ring-slate-700">
          <User className="h-4 w-4" />
        </div>
      )}
    </div>
  );
}
