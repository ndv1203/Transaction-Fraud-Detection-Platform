import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertOctagon,
  DollarSign,
  Percent,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatPct, formatUsd, fraudApi } from "../api/client";
import type {
  CategoryMetricItem,
  DashboardOverviewResponse,
} from "../types/fraud";

export const OverviewPage: React.FC = () => {
  const [days, setDays] = useState(30);
  const [overview, setOverview] = useState<DashboardOverviewResponse | null>(null);
  const [categories, setCategories] = useState<CategoryMetricItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async (windowDays: number) => {
    setLoading(true);
    setError(null);
    try {
      const [ov, dist] = await Promise.all([
        fraudApi.getDashboardOverview(windowDays),
        fraudApi.getFraudDistribution(),
      ]);
      setOverview(ov);
      setCategories(dist.categories);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load executive overview metrics."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData(days);
  }, [days]);

  const kpiCards = overview
    ? [
        {
          label: "Total Transactions",
          value: overview.total_transactions.toLocaleString(),
          sub: `Rolling ${days}-day window`,
          icon: Activity,
          accent: "text-blue-400",
        },
        {
          label: "Total Volume ($)",
          value: formatUsd(overview.total_volume_usd),
          sub: "Processed USD volume",
          icon: DollarSign,
          accent: "text-emerald-400",
        },
        {
          label: "Suspicious Transactions",
          value: overview.suspicious_transactions.toLocaleString(),
          sub: "Model / rule flagged (is_flagged)",
          icon: ShieldAlert,
          accent: "text-amber-400",
        },
        {
          label: "Confirmed Fraud",
          value: overview.confirmed_fraud_transactions.toLocaleString(),
          sub: "Verified ground-truth fraud",
          icon: AlertOctagon,
          accent: "text-red-400",
        },
        {
          label: "Suspicious Exposure ($)",
          value: formatUsd(overview.suspicious_amount_usd),
          sub: `Confirmed loss: ${formatUsd(overview.confirmed_fraud_amount_usd)}`,
          icon: ShieldCheck,
          accent: "text-amber-300",
        },
        {
          label: "Suspicious vs Fraud Rate",
          value: `${formatPct(overview.suspicious_rate)} / ${formatPct(overview.confirmed_fraud_rate)}`,
          sub: "Flagged % vs Confirmed %",
          icon: Percent,
          accent: "text-red-300",
        },
      ]
    : [];

  const chartData = categories.map((c) => ({
    category: c.category_code,
    suspiciousRatePct: Number((Number(c.suspicious_rate) * 100).toFixed(2)),
    confirmedRatePct: Number((Number(c.confirmed_fraud_rate) * 100).toFixed(2)),
    totalTx: c.total_transactions,
    isOnline: c.is_online_channel,
  }));

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">Executive Overview</h1>
          <p className="text-sm text-slate-400">
            Real-time KPI separation between Flagged Suspicious Activity and Confirmed
            Fraud.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-2 text-sm text-slate-200 focus:border-blue-500 focus:outline-none"
          >
            <option value={7}>Last 7 days</option>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
            <option value={365}>Last 365 days</option>
          </select>
          <button
            type="button"
            onClick={() => void loadData(days)}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-[#111827] px-3.5 py-2 text-sm font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
          <p className="font-semibold">Backend Connection Error</p>
          <p className="mt-1 text-xs text-red-200/80">
            {error} — Ensure FastAPI is running via{" "}
            <code className="font-mono">uv run python scripts/run_app.py</code>.
          </p>
        </div>
      )}

      {/* 6 KPI Cards */}
      {loading && !overview ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div
              key={idx}
              className="h-28 animate-pulse rounded-xl border border-slate-800 bg-[#111827]"
            />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {kpiCards.map((card) => {
            const Icon = card.icon;
            return (
              <div
                key={card.label}
                className="rounded-xl border border-slate-800 bg-[#111827] p-5 transition hover:border-slate-700"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    {card.label}
                  </span>
                  <Icon className={`h-4 w-4 ${card.accent}`} />
                </div>
                <p className="mt-3 font-mono text-2xl font-bold text-slate-100 tabular-nums">
                  {card.value}
                </p>
                <p className="mt-1 text-xs text-slate-500">{card.sub}</p>
              </div>
            );
          })}
        </div>
      )}

      {/* Category Distribution Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="text-base font-semibold text-slate-100">
            Suspicious vs Confirmed Fraud Rate by Category (%)
          </h2>
          <p className="mb-4 text-xs text-slate-400">
            Comparison across Sparkov spending categories (server-side PostgreSQL
            aggregation).
          </p>
          {chartData.length === 0 ? (
            <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-slate-800 text-sm text-slate-500">
              No scored transactions yet. Use the Live Scorer tab to score a sample
              transaction.
            </div>
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={chartData}
                  layout="vertical"
                  margin={{ top: 5, right: 20, left: 40, bottom: 5 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
                  <XAxis type="number" stroke="#94A3B8" fontSize={12} unit="%" />
                  <YAxis
                    type="category"
                    dataKey="category"
                    stroke="#CBD5E1"
                    fontSize={11}
                    width={100}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0B1120",
                      borderColor: "#334155",
                      borderRadius: "8px",
                    }}
                  />
                  <Legend />
                  <Bar
                    dataKey="suspiciousRatePct"
                    name="Suspicious %"
                    fill="#F59E0B"
                    radius={[0, 4, 4, 0]}
                  />
                  <Bar
                    dataKey="confirmedRatePct"
                    name="Confirmed Fraud %"
                    fill="#EF4444"
                    radius={[0, 4, 4, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-800 bg-[#111827] p-5">
          <h2 className="text-base font-semibold text-slate-100">
            Transaction Volume by Category (Online vs In-Person)
          </h2>
          <p className="mb-4 text-xs text-slate-400">
            Red/Blue highlight distinguishes Online (*_net) vs In-Person channels.
          </p>
          {chartData.length === 0 ? (
            <div className="flex h-64 items-center justify-center rounded-lg border border-dashed border-slate-800 text-sm text-slate-500">
              No category volume available yet.
            </div>
          ) : (
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={chartData}
                  margin={{ top: 5, right: 20, left: 0, bottom: 35 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#1F2937" />
                  <XAxis
                    dataKey="category"
                    stroke="#94A3B8"
                    fontSize={11}
                    angle={-25}
                    textAnchor="end"
                  />
                  <YAxis stroke="#94A3B8" fontSize={12} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0B1120",
                      borderColor: "#334155",
                      borderRadius: "8px",
                    }}
                  />
                  <Bar dataKey="totalTx" name="Transactions" radius={[4, 4, 0, 0]}>
                    {chartData.map((entry) => (
                      <Cell
                        key={entry.category}
                        fill={entry.isOnline ? "#EF4444" : "#3B82F6"}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
