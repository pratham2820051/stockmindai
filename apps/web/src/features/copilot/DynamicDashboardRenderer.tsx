import React, { useMemo, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertTriangle,
  ArrowDownUp,
  Download,
  FileSpreadsheet,
  Printer,
  RefreshCw,
  Sparkles,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import { formatINR } from "@/services/api";
import {
  ALLOWED_DATE_RANGES,
  DATE_RANGE_LABELS,
  DashboardFilters,
  DashboardSpec,
  DashboardSpecSchema,
  WidgetSpec,
  sanitizeCsvCell,
} from "./dashboardSchema";

const CHART_COLORS = ["#6D5EF8", "#16A394", "#F59E0B", "#EC4899", "#3B82F6", "#10B981"];

function formatValue(val: unknown, fmt: WidgetSpec["format"]): string {
  if (val === null || val === undefined) return "—";
  const num = Number(val);
  if (Number.isNaN(num) || fmt === "text") return String(val);
  if (fmt === "currency") return formatINR(num);
  if (fmt === "percent") return `${num.toFixed(1)}%`;
  return num.toLocaleString("en-IN");
}

function formatColHeader(col: string): string {
  return col.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function isCurrencyCol(col: string): boolean {
  return ["revenue", "price", "current_price", "recommended_price", "average_order_value"].includes(col);
}

export function DashboardFiltersBar({
  filters,
  loading,
  onChangeDateRange,
  onRefresh,
}: {
  filters: DashboardFilters;
  loading?: boolean;
  onChangeDateRange: (nextRange: DashboardFilters["date_range"]) => void;
  onRefresh: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <select
        aria-label="Dashboard Date Range"
        value={filters.date_range}
        disabled={loading}
        onChange={(e) => onChangeDateRange(e.target.value as DashboardFilters["date_range"])}
        className="rounded-xl border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-medium text-[#171717] outline-none focus:border-[#6D5EF8]"
      >
        {ALLOWED_DATE_RANGES.map((r) => (
          <option key={r} value={r}>
            {DATE_RANGE_LABELS[r]}
          </option>
        ))}
      </select>
      <button
        type="button"
        onClick={onRefresh}
        disabled={loading}
        className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5E7EB] bg-white px-3 py-1.5 text-xs font-medium text-[#171717] hover:border-[#6D5EF8] transition disabled:opacity-50"
      >
        <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
        Refresh
      </button>
    </div>
  );
}

export function DashboardExportMenu({
  spec,
  datasets,
}: {
  spec: DashboardSpec;
  datasets: Record<string, any>;
}) {
  const handleExportCsv = () => {
    const lines: string[] = [
      sanitizeCsvCell(spec.title),
      sanitizeCsvCell(spec.description),
      "",
    ];
    for (const [dsId, payload] of Object.entries(datasets)) {
      lines.push(sanitizeCsvCell(`Dataset: ${dsId}`));
      if (Array.isArray(payload) && payload.length > 0) {
        const headers = Object.keys(payload[0]);
        lines.push(headers.map(sanitizeCsvCell).join(","));
        for (const row of payload) {
          lines.push(headers.map((h) => sanitizeCsvCell(row[h])).join(","));
        }
      } else if (payload && typeof payload === "object") {
        const headers = Object.keys(payload);
        lines.push(headers.map(sanitizeCsvCell).join(","));
        lines.push(headers.map((h) => sanitizeCsvCell((payload as Record<string, unknown>)[h])).join(","));
      }
      lines.push("");
    }
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${spec.title.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="flex items-center gap-1.5">
      <button
        type="button"
        onClick={handleExportCsv}
        className="inline-flex items-center gap-1 rounded-xl border border-[#E5E7EB] bg-white px-2.5 py-1.5 text-xs font-medium text-[#171717] hover:border-[#6D5EF8] transition"
        title="Export dashboard data as CSV"
      >
        <FileSpreadsheet className="h-3.5 w-3.5 text-[#16A394]" />
        CSV
      </button>
      <button
        type="button"
        onClick={() => window.print()}
        className="inline-flex items-center gap-1 rounded-xl border border-[#E5E7EB] bg-white px-2.5 py-1.5 text-xs font-medium text-[#171717] hover:border-[#6D5EF8] transition"
        title="Print / Save as PDF"
      >
        <Printer className="h-3.5 w-3.5 text-[#6D5EF8]" />
        PDF
      </button>
    </div>
  );
}

function DynamicKPICard({ widget, data }: { widget: WidgetSpec; data: any }) {
  const value = data && typeof data === "object" && !Array.isArray(data) ? data[widget.field || ""] : undefined;
  const delta =
    widget.delta_field && data && typeof data === "object" && !Array.isArray(data)
      ? Number(data[widget.delta_field])
      : null;

  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-4 flex flex-col justify-between">
      <div className="text-xs font-medium text-[#6B7280]">{widget.title}</div>
      <div className="mt-2 flex items-baseline justify-between gap-2">
        <div className="font-display text-2xl font-bold text-[#171717] tabular-nums">
          {formatValue(value, widget.format)}
        </div>
        {delta !== null && !Number.isNaN(delta) && (
          <span
            className={`inline-flex items-center gap-0.5 rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
              delta >= 0 ? "bg-[#E6F7F5] text-[#16A394]" : "bg-red-50 text-[#DC2626]"
            }`}
          >
            {delta >= 0 ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
            {delta >= 0 ? `+${delta}%` : `${delta}%`}
          </span>
        )}
      </div>
      {widget.subtitle && <div className="mt-1 text-[11px] text-[#6B7280]">{widget.subtitle}</div>}
    </div>
  );
}

function EmptyWidget({ title }: { title: string }) {
  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5 flex flex-col items-center justify-center min-h-[220px] text-center">
      <div className="text-sm font-semibold text-[#171717]">{title}</div>
      <p className="text-xs text-[#6B7280] mt-1">No records matched the selected period or filter.</p>
    </div>
  );
}

function DynamicLineChart({ widget, rows }: { widget: WidgetSpec; rows: any[] }) {
  if (!rows.length) return <EmptyWidget title={widget.title} />;
  const xKey = widget.x_field || "period";
  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
      <h3 className="font-display text-sm font-bold text-[#171717] mb-3">{widget.title}</h3>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
            <XAxis dataKey={xKey} tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {widget.y_fields.map((yf, idx) => (
              <Line
                key={yf}
                type="monotone"
                dataKey={yf}
                name={formatColHeader(yf)}
                stroke={CHART_COLORS[idx % CHART_COLORS.length]}
                strokeWidth={2.5}
                dot={{ r: 2.5 }}
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function DynamicBarChart({ widget, rows }: { widget: WidgetSpec; rows: any[] }) {
  if (!rows.length) return <EmptyWidget title={widget.title} />;
  const xKey = widget.x_field || "name";
  const sliced = widget.limit ? rows.slice(0, widget.limit) : rows;
  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
      <h3 className="font-display text-sm font-bold text-[#171717] mb-3">{widget.title}</h3>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={sliced}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
            <XAxis dataKey={xKey} tick={{ fontSize: 10 }} interval={0} angle={-12} textAnchor="end" height={46} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {widget.y_fields.map((yf, idx) => (
              <Bar
                key={yf}
                dataKey={yf}
                name={formatColHeader(yf)}
                fill={CHART_COLORS[idx % CHART_COLORS.length]}
                radius={[4, 4, 0, 0]}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function DynamicAreaChart({ widget, rows }: { widget: WidgetSpec; rows: any[] }) {
  if (!rows.length) return <EmptyWidget title={widget.title} />;
  const xKey = widget.x_field || "period";
  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
      <h3 className="font-display text-sm font-bold text-[#171717] mb-3">{widget.title}</h3>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={rows}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
            <XAxis dataKey={xKey} tick={{ fontSize: 10 }} />
            <YAxis tick={{ fontSize: 10 }} />
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {widget.y_fields.map((yf, idx) => (
              <Area
                key={yf}
                type="monotone"
                dataKey={yf}
                name={formatColHeader(yf)}
                stroke={CHART_COLORS[idx % CHART_COLORS.length]}
                fill={idx === 0 ? "#EFEFFD" : "#E6F7F5"}
                strokeWidth={2.5}
              />
            ))}
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function DynamicPieChart({ widget, rows }: { widget: WidgetSpec; rows: any[] }) {
  if (!rows.length) return <EmptyWidget title={widget.title} />;
  const nameKey = widget.x_field || "category";
  const valueKey = widget.y_fields[0] || "revenue";
  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
      <h3 className="font-display text-sm font-bold text-[#171717] mb-3">{widget.title}</h3>
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <PieChart>
            <Pie data={rows} dataKey={valueKey} nameKey={nameKey} cx="50%" cy="50%" innerRadius={48} outerRadius={84} paddingAngle={2}>
              {rows.map((_, idx) => (
                <Cell key={idx} fill={CHART_COLORS[idx % CHART_COLORS.length]} />
              ))}
            </Pie>
            <Tooltip />
            <Legend wrapperStyle={{ fontSize: 11 }} />
          </PieChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function DynamicDataTable({ widget, rows }: { widget: WidgetSpec; rows: any[] }) {
  const [sortCol, setSortCol] = useState<string | null>(null);
  const [sortAsc, setSortAsc] = useState(false);
  const [search, setSearch] = useState("");

  const cols = widget.columns.length > 0 ? widget.columns : rows[0] ? Object.keys(rows[0]).slice(0, 6) : [];

  const filteredAndSorted = useMemo(() => {
    let list = widget.limit ? rows.slice(0, widget.limit) : [...rows];
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      list = list.filter((r) => cols.some((c) => String(r[c] ?? "").toLowerCase().includes(q)));
    }
    if (sortCol) {
      list.sort((a, b) => {
        const av = a[sortCol];
        const bv = b[sortCol];
        const an = Number(av);
        const bn = Number(bv);
        if (!Number.isNaN(an) && !Number.isNaN(bn)) return sortAsc ? an - bn : bn - an;
        return sortAsc ? String(av ?? "").localeCompare(String(bv ?? "")) : String(bv ?? "").localeCompare(String(av ?? ""));
      });
    }
    return list;
  }, [rows, widget.limit, search, sortCol, sortAsc, cols]);

  if (!rows.length) return <EmptyWidget title={widget.title} />;

  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h3 className="font-display text-sm font-bold text-[#171717]">{widget.title}</h3>
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Filter rows..."
          className="rounded-lg border border-[#E5E7EB] bg-[#F7F7F5] px-2.5 py-1 text-xs outline-none focus:border-[#6D5EF8]"
        />
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead>
            <tr className="border-b border-[#E5E7EB] bg-[#F7F7F5] text-[#6B7280]">
              {cols.map((col) => (
                <th key={col} className="p-2.5 font-semibold whitespace-nowrap">
                  <button
                    type="button"
                    onClick={() => {
                      if (sortCol === col) setSortAsc(!sortAsc);
                      else {
                        setSortCol(col);
                        setSortAsc(false);
                      }
                    }}
                    className="inline-flex items-center gap-1 hover:text-[#171717]"
                  >
                    {formatColHeader(col)}
                    <ArrowDownUp className="h-3 w-3 opacity-60" />
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-[#E5E7EB] tabular-nums">
            {filteredAndSorted.map((row, idx) => (
              <tr key={idx} className="hover:bg-[#F7F7F5]/60">
                {cols.map((col) => (
                  <td key={col} className="p-2.5 whitespace-nowrap">
                    {isCurrencyCol(col) ? formatINR(Number(row[col] || 0)) : String(row[col] ?? "—")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function DynamicInventoryAlert({ widget, rows }: { widget: WidgetSpec; rows: any[] }) {
  if (!rows.length) return <EmptyWidget title={widget.title} />;
  const sliced = widget.limit ? rows.slice(0, widget.limit) : rows;
  return (
    <div className="rounded-2xl border border-[#E5E7EB] bg-white p-5">
      <div className="flex items-center gap-2 mb-3">
        <AlertTriangle className="h-4 w-4 text-[#D97706]" />
        <h3 className="font-display text-sm font-bold text-[#171717]">{widget.title}</h3>
      </div>
      <div className="space-y-2 max-h-64 overflow-y-auto">
        {sliced.map((item, idx) => (
          <div key={idx} className="flex items-center justify-between rounded-xl border border-[#E5E7EB] bg-[#F7F7F5] px-3 py-2 text-xs">
            <div className="min-w-0 pr-2">
              <div className="font-semibold text-[#171717] truncate">{item.name}</div>
              <div className="text-[11px] text-[#6B7280]">{item.sku}</div>
            </div>
            <div className="text-right shrink-0 tabular-nums">
              <span
                className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                  item.stock_quantity === 0 ? "bg-red-100 text-[#DC2626]" : "bg-amber-100 text-[#D97706]"
                }`}
              >
                {item.stock_quantity} left (min {item.reorder_point})
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function DashboardInsightCard({ title, insights }: { title: string; insights: string[] }) {
  if (!insights.length) return null;
  return (
    <div className="rounded-2xl border border-[#6D5EF8]/25 bg-[#EFEFFD]/60 p-5">
      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-[#6D5EF8]">
        <Sparkles className="h-4 w-4" />
        {title}
      </div>
      <ul className="mt-2.5 space-y-1.5 text-xs text-[#171717]">
        {insights.map((ins, i) => (
          <li key={i} className="flex items-start gap-2">
            <span className="mt-1 h-1.5 w-1.5 rounded-full bg-[#6D5EF8] shrink-0" />
            <span>{ins}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

const SPAN_CLASS: Record<number, string> = {
  1: "col-span-1",
  2: "col-span-1 md:col-span-2",
  3: "col-span-1 md:col-span-2 lg:col-span-3",
  4: "col-span-1 md:col-span-2 lg:col-span-4",
};

export function DynamicDashboardRenderer({
  spec,
  datasets,
  loading = false,
}: {
  spec: DashboardSpec;
  datasets: Record<string, any>;
  loading?: boolean;
}) {
  const parsed = DashboardSpecSchema.safeParse(spec);
  if (!parsed.success) {
    return (
      <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-xs text-[#DC2626]">
        Invalid dashboard specification rejected by schema guard.
      </div>
    );
  }

  if (loading) {
    return (
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 animate-pulse">
        {[1, 2, 3, 4].map((n) => (
          <div key={n} className="h-24 rounded-2xl bg-[#E5E7EB]/60" />
        ))}
        <div className="col-span-1 md:col-span-2 lg:col-span-4 h-64 rounded-2xl bg-[#E5E7EB]/60" />
      </div>
    );
  }

  const validSpec = parsed.data;

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
      {validSpec.layout.map((widget) => {
        const data = datasets[widget.data_source_id];
        const rows = Array.isArray(data) ? data : [];
        const spanCls = SPAN_CLASS[widget.span] || "col-span-1 md:col-span-2";

        let content: React.ReactNode = null;
        switch (widget.type) {
          case "kpi":
            content = <DynamicKPICard widget={widget} data={data} />;
            break;
          case "line_chart":
            content = <DynamicLineChart widget={widget} rows={rows} />;
            break;
          case "bar_chart":
          case "comparison_chart":
          case "forecast_chart":
            content = <DynamicBarChart widget={widget} rows={rows} />;
            break;
          case "area_chart":
            content = <DynamicAreaChart widget={widget} rows={rows} />;
            break;
          case "pie_chart":
            content = <DynamicPieChart widget={widget} rows={rows} />;
            break;
          case "table":
          case "reorder_table":
            content = <DynamicDataTable widget={widget} rows={rows} />;
            break;
          case "inventory_alerts":
            content = <DynamicInventoryAlert widget={widget} rows={rows} />;
            break;
          case "insight_summary":
            content = <DashboardInsightCard title={widget.title} insights={validSpec.insights} />;
            break;
        }

        return (
          <div key={widget.id} className={spanCls}>
            {content}
          </div>
        );
      })}
    </div>
  );
}
