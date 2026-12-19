import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ChartBlock } from "../types/chat";

function formatMoney(value: number, currency: string): string {
  const symbol =
    ({ INR: "₹", USD: "$", EUR: "€", GBP: "£" } as Record<string, string>)[
      currency.toUpperCase()
    ] ?? `${currency} `;
  return `${symbol}${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
}

export function SalesChart({ block }: { block: ChartBlock }) {
  const [chartMode, setChartMode] = useState<"bar" | "line">(block.chartType);
  const [metric, setMetric] = useState<"revenue" | "completed_orders">("revenue");

  const metricLabel =
    metric === "revenue" ? `Revenue (${block.currency})` : "Completed Orders";

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {block.title}
        </h4>
        <div className="flex items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setMetric("revenue")}
              className={`rounded-md px-2.5 py-1 transition ${
                metric === "revenue"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Revenue
            </button>
            <button
              type="button"
              onClick={() => setMetric("completed_orders")}
              className={`rounded-md px-2.5 py-1 transition ${
                metric === "completed_orders"
                  ? "bg-indigo-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Orders
            </button>
          </div>
          <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setChartMode("bar")}
              className={`rounded-md px-2.5 py-1 transition ${
                chartMode === "bar"
                  ? "bg-slate-800 text-slate-100"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Bar
            </button>
            <button
              type="button"
              onClick={() => setChartMode("line")}
              className={`rounded-md px-2.5 py-1 transition ${
                chartMode === "line"
                  ? "bg-slate-800 text-slate-100"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              Line
            </button>
          </div>
        </div>
      </div>

      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {chartMode === "bar" ? (
            <BarChart data={block.data} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey={block.xKey} stroke="#94a3b8" fontSize={11} />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
                formatter={(val) => {
                  const num = Number(val ?? 0);
                  return metric === "revenue"
                    ? [formatMoney(num, block.currency), metricLabel]
                    : [num, metricLabel];
                }}
              />
              <Bar dataKey={metric} fill="#6366f1" radius={[4, 4, 0, 0]} />
            </BarChart>
          ) : (
            <LineChart data={block.data} margin={{ top: 8, right: 12, left: 4, bottom: 4 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey={block.xKey} stroke="#94a3b8" fontSize={11} />
              <YAxis stroke="#94a3b8" fontSize={11} />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#0f172a",
                  borderColor: "#334155",
                  borderRadius: "8px",
                  fontSize: "12px",
                }}
                formatter={(val) => {
                  const num = Number(val ?? 0);
                  return metric === "revenue"
                    ? [formatMoney(num, block.currency), metricLabel]
                    : [num, metricLabel];
                }}
              />
              <Line
                type="monotone"
                dataKey={metric}
                stroke="#818cf8"
                strokeWidth={2.5}
                dot={{ r: 3, fill: "#6366f1" }}
              />
            </LineChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}
