import { z } from "zod";

export const ALLOWED_WIDGET_TYPES = [
  "kpi",
  "line_chart",
  "bar_chart",
  "area_chart",
  "pie_chart",
  "comparison_chart",
  "table",
  "inventory_alerts",
  "forecast_chart",
  "reorder_table",
  "insight_summary",
] as const;

export const ALLOWED_DATE_RANGES = [
  "last_7_days",
  "last_14_days",
  "last_30_days",
  "last_60_days",
  "last_90_days",
] as const;

export const ALLOWED_DATA_SOURCES = [
  "revenue_summary",
  "daily_revenue",
  "period_comparison",
  "top_products",
  "bottom_products",
  "category_contribution",
  "customer_metrics",
  "inventory_alerts",
  "demand_forecast",
  "return_analytics",
  "reorder_recommendations",
  "pricing_recommendations",
  "marketing_campaigns",
] as const;

export const DashboardFiltersSchema = z.object({
  date_range: z.enum(ALLOWED_DATE_RANGES).default("last_30_days"),
  limit: z.number().int().min(1).max(50).default(10),
  category: z.string().max(80).nullable().optional(),
});

export const WidgetSpecSchema = z.object({
  id: z.string().regex(/^[a-zA-Z0-9_-]{1,64}$/),
  type: z.enum(ALLOWED_WIDGET_TYPES),
  title: z.string().min(1).max(120),
  subtitle: z.string().max(200).nullable().optional(),
  data_source_id: z.enum(ALLOWED_DATA_SOURCES),
  field: z.string().nullable().optional(),
  format: z.enum(["currency", "number", "percent", "text"]).default("number"),
  delta_field: z.string().nullable().optional(),
  x_field: z.string().nullable().optional(),
  y_fields: z.array(z.string()).max(5).default([]),
  columns: z.array(z.string()).max(10).default([]),
  limit: z.number().int().min(1).max(50).nullable().optional(),
  span: z.union([z.literal(1), z.literal(2), z.literal(3), z.literal(4)]).default(2),
});

export const DashboardSpecSchema = z.object({
  title: z.string().min(1).max(140),
  description: z.string().max(320).default(""),
  filters: DashboardFiltersSchema.default({ date_range: "last_30_days", limit: 10 }),
  layout: z.array(WidgetSpecSchema).min(1).max(16),
  insights: z.array(z.string()).max(8).default([]),
  suggested_questions: z.array(z.string()).max(6).default([]),
});

export type DashboardFilters = z.infer<typeof DashboardFiltersSchema>;
export type WidgetSpec = z.infer<typeof WidgetSpecSchema>;
export type DashboardSpec = z.infer<typeof DashboardSpecSchema>;

export interface SavedDashboardItem {
  id: number;
  name: string;
  description: string;
  spec: DashboardSpec;
  filters: DashboardFilters;
  conversation_id?: number | null;
  created_at: string;
  updated_at: string;
}

export const DATE_RANGE_LABELS: Record<string, string> = {
  last_7_days: "Last 7 Days",
  last_14_days: "Last 14 Days",
  last_30_days: "Last 30 Days",
  last_60_days: "Last 60 Days",
  last_90_days: "Last 90 Days",
};

export function sanitizeCsvCell(value: unknown): string {
  const str = String(value ?? "");
  const safe = /^[=+\-@]/.test(str) ? `'${str}` : str;
  return `"${safe.replace(/"/g, '""')}"`;
}
