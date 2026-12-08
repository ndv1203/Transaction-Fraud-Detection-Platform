import React, { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, RefreshCw, ShieldAlert } from "lucide-react";
import { formatUsd, fraudApi, maskCardNumber } from "../api/client";
import { AlertDrawer } from "../components/AlertDrawer";
import { RiskBadge, StatusBadge } from "../components/Badges";
import type { AlertItem, AlertStatus } from "../types/fraud";

const STATUS_FILTERS: Array<AlertStatus | "ALL"> = [
  "ALL",
  "NEW",
  "INVESTIGATING",
  "CONFIRMED_FRAUD",
  "FALSE_POSITIVE",
];

export const AlertsPage: React.FC = () => {
  const [statusFilter, setStatusFilter] = useState<AlertStatus | "ALL">("ALL");
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [selectedAlert, setSelectedAlert] = useState<AlertItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fraudApi.listAlerts({
        alert_status: statusFilter,
        page,
        page_size: pageSize,
      });
      setAlerts(res.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load fraud alerts.");
    } finally {
      setLoading(false);
    }
  }, [statusFilter, page]);

  useEffect(() => {
    void fetchAlerts();
  }, [fetchAlerts]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-100">
            Fraud Alerts & Investigation Queue
          </h1>
          <p className="text-sm text-slate-400">
            Click any alert row to inspect triggered rules, 24-hour card history, and
            submit an analyst decision.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void fetchAlerts()}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-700 bg-[#111827] px-3.5 py-2 text-sm font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Refresh Queue
        </button>
      </div>

      {/* Status Filter Pills */}
      <div className="flex flex-wrap gap-2">
        {STATUS_FILTERS.map((st) => {
          const active = statusFilter === st;
          return (
            <button
              key={st}
              type="button"
              onClick={() => {
                setStatusFilter(st);
                setPage(1);
              }}
              className={`rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
                active
                  ? "border-blue-500 bg-blue-500/20 text-blue-300"
                  : "border-slate-800 bg-[#111827] text-slate-400 hover:border-slate-700 hover:text-slate-200"
              }`}
            >
              {st.replace("_", " ")}
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300">
          {error}
        </div>
      )}

      {/* Alerts Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800 bg-[#111827]">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-[#0B1120] text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Alert ID</th>
                <th className="px-4 py-3">Card</th>
                <th className="px-4 py-3">Merchant & Category</th>
                <th className="px-4 py-3 text-right">Amount</th>
                <th className="px-4 py-3 text-right">Risk Score</th>
                <th className="px-4 py-3">Risk Level</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Event Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-slate-400">
                    Loading alert queue...
                  </td>
                </tr>
              ) : alerts.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-12 text-center text-slate-500">
                    <ShieldAlert className="mx-auto mb-2 h-8 w-8 text-slate-600" />
                    No alerts matching filter{" "}
                    <span className="font-semibold text-slate-300">{statusFilter}</span>.
                  </td>
                </tr>
              ) : (
                alerts.map((item) => (
                  <tr
                    key={item.alert_id}
                    onClick={() => setSelectedAlert(item)}
                    className="cursor-pointer transition hover:bg-[#182234]"
                  >
                    <td className="px-4 py-3 font-mono text-xs font-semibold text-blue-300">
                      #{item.alert_id}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-200">
                      {maskCardNumber(item.cc_num)}
                    </td>
                    <td className="px-4 py-3">
                      <p className="max-w-[200px] truncate font-medium text-slate-100">
                        {item.merchant_name}
                      </p>
                      <p className="font-mono text-xs text-slate-400">{item.category}</p>
                    </td>
                    <td className="px-4 py-3 text-right font-mono font-semibold text-slate-100 tabular-nums">
                      {formatUsd(item.amt)}
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-slate-200 tabular-nums">
                      {(Number(item.risk_score) * 100).toFixed(1)}%
                    </td>
                    <td className="px-4 py-3">
                      <RiskBadge level={item.risk_level} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={item.alert_status} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-400">
                      {new Date(item.event_time).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-slate-800 px-4 py-3 text-xs text-slate-400">
          <span>
            Page <strong className="text-slate-200">{page}</strong> · Showing{" "}
            <strong className="text-slate-200">{alerts.length}</strong> records
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Prev
            </button>
            <button
              type="button"
              disabled={alerts.length < pageSize}
              onClick={() => setPage((p) => p + 1)}
              className="inline-flex items-center gap-1 rounded-md border border-slate-700 px-2.5 py-1 text-slate-300 hover:bg-slate-800 disabled:opacity-40"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Investigation Slide-Over Drawer */}
      <AlertDrawer
        alert={selectedAlert}
        onClose={() => setSelectedAlert(null)}
        onUpdated={() => void fetchAlerts()}
      />
    </div>
  );
};
