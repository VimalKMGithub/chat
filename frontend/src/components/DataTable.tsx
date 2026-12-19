import { useMemo, useState } from "react";
import { ArrowUpDown, Download } from "lucide-react";
import type { TableBlock } from "../types/chat";

function formatCell(
  val: string | number | boolean | null | undefined,
  format: "currency" | undefined,
  currency: string
): string {
  if (val === null || val === undefined) return "—";
  if (format === "currency") {
    const symbol =
      ({ INR: "₹", USD: "$", EUR: "€", GBP: "£" } as Record<string, string>)[
        currency.toUpperCase()
      ] ?? `${currency} `;
    return `${symbol}${Number(val).toLocaleString(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  }
  return String(val);
}

const STATUS_BADGE: Record<string, string> = {
  completed: "bg-emerald-500/15 text-emerald-400",
  in_stock: "bg-emerald-500/15 text-emerald-400",
  pending: "bg-amber-500/15 text-amber-300",
  low_stock: "bg-amber-500/15 text-amber-300",
  cancelled: "bg-slate-600/30 text-slate-300",
  refunded: "bg-rose-500/15 text-rose-400",
  out_of_stock: "bg-rose-500/15 text-rose-400",
};

export function DataTable({ block }: { block: TableBlock }) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortAsc, setSortAsc] = useState<boolean>(false);

  const sortedRows = useMemo(() => {
    if (!sortKey) return block.rows;
    return [...block.rows].sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      if (av === bv) return 0;
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === "number" && typeof bv === "number") {
        return sortAsc ? av - bv : bv - av;
      }
      return sortAsc
        ? String(av).localeCompare(String(bv))
        : String(bv).localeCompare(String(av));
    });
  }, [block.rows, sortKey, sortAsc]);

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortAsc(!sortAsc);
    } else {
      setSortKey(key);
      setSortAsc(false);
    }
  };

  const handleExportCsv = () => {
    const header = block.columns.map((c) => `"${c.label.replace(/"/g, '""')}"`).join(",");
    const lines = sortedRows.map((row) =>
      block.columns
        .map((c) => `"${String(row[c.key] ?? "").replace(/"/g, '""')}"`)
        .join(",")
    );
    const blob = new Blob([[header, ...lines].join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "store-analytics.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/70 p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
          {block.title}
        </h4>
        {block.rows.length > 0 && (
          <button
            type="button"
            onClick={handleExportCsv}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-300 transition hover:border-slate-500 hover:text-white"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </button>
        )}
      </div>

      {block.rows.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-800 py-6 text-center text-sm text-slate-400">
          No matching records for this period.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-xs text-slate-400">
                {block.columns.map((col) => (
                  <th
                    key={col.key}
                    onClick={() => handleSort(col.key)}
                    className={`cursor-pointer select-none px-3 py-2 font-medium hover:text-slate-200 ${
                      col.align === "right" ? "text-right" : "text-left"
                    }`}
                  >
                    <span className="inline-flex items-center gap-1">
                      {col.label}
                      <ArrowUpDown className="h-3 w-3 opacity-60" />
                    </span>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {sortedRows.map((row, idx) => (
                <tr key={idx} className="hover:bg-slate-800/40">
                  {block.columns.map((col) => {
                    const raw = row[col.key];
                    const rawStr = String(raw ?? "");
                    const isBadge =
                      (col.key === "status" || col.key === "stock_status") &&
                      rawStr in STATUS_BADGE;

                    return (
                      <td
                        key={col.key}
                        className={`whitespace-nowrap px-3 py-2 text-slate-200 ${
                          col.align === "right" ? "text-right font-mono text-xs" : ""
                        }`}
                      >
                        {isBadge ? (
                          <span
                            className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_BADGE[rawStr]}`}
                          >
                            {rawStr.replace(/_/g, " ")}
                          </span>
                        ) : (
                          formatCell(raw, col.format, block.currency)
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
