export type DbMode = "postgrest" | "postgres";

export interface StoreProfile {
  id: number;
  name: string;
  timezone: string;
  currency: string;
}

export interface HealthResponse {
  status: string;
  db: {
    default_mode: DbMode;
    postgres?: { ok: boolean; error?: string };
    postgrest?: { ok: boolean; stores_count?: number; error?: string };
  };
  llm: {
    provider: string;
    model: string;
    has_credentials: boolean;
  };
}

export interface KpiCardItem {
  label: string;
  value: string;
  changePercent?: number | null;
  subtitle?: string;
}

export interface KpiCardsBlock {
  type: "kpi_cards";
  title: string;
  cards: KpiCardItem[];
}

export interface ChartBlock {
  type: "chart";
  title: string;
  chartType: "bar" | "line";
  xKey: string;
  currency: string;
  series: { key: string; label: string }[];
  data: Record<string, string | number | null>[];
}

export interface TableColumn {
  key: string;
  label: string;
  align?: "left" | "right";
  format?: "currency";
}

export interface TableBlock {
  type: "table";
  title: string;
  columns: TableColumn[];
  currency: string;
  rows: Record<string, string | number | boolean | null>[];
}

export type UiBlock = KpiCardsBlock | ChartBlock | TableBlock;

export interface ToolActivity {
  name: string;
  summary?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  badge?: string;
  tools?: ToolActivity[];
  uiBlocks?: UiBlock[];
  isStreaming?: boolean;
  isError?: boolean;
}
