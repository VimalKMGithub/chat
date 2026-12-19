import { TrendingDown, TrendingUp } from "lucide-react";
import type { KpiCardsBlock } from "../types/chat";

export function KpiCardGrid({ block }: { block: KpiCardsBlock }) {
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <h4 className="mb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
        {block.title}
      </h4>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {block.cards.map((card) => {
          const pct = card.changePercent;
          const hasPct = pct !== null && pct !== undefined;
          const isPositive = (pct ?? 0) >= 0;

          return (
            <div
              key={card.label}
              className="rounded-lg border border-slate-800/90 bg-slate-950/70 p-3.5"
            >
              <div className="text-xs text-slate-400">{card.label}</div>
              <div className="mt-1 flex items-baseline justify-between gap-2">
                <span className="text-lg font-semibold text-slate-100">{card.value}</span>
                {hasPct && (
                  <span
                    className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ${
                      isPositive
                        ? "bg-emerald-500/15 text-emerald-400"
                        : "bg-rose-500/15 text-rose-400"
                    }`}
                  >
                    {isPositive ? (
                      <TrendingUp className="h-3 w-3" />
                    ) : (
                      <TrendingDown className="h-3 w-3" />
                    )}
                    {isPositive ? "+" : ""}
                    {pct}%
                  </span>
                )}
              </div>
              {card.subtitle && (
                <div className="mt-1.5 text-[11px] text-slate-400">{card.subtitle}</div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
