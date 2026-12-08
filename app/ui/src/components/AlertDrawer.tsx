import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  CreditCard,
  ShieldAlert,
  X,
} from "lucide-react";
import { fraudApi, formatUsd, maskCardNumber } from "../api/client";
import type {
  AlertItem,
  AlertStatus,
  TransactionDetailResponse,
} from "../types/fraud";
import { RiskBadge, StatusBadge } from "./Badges";
import { RiskGauge } from "./RiskGauge";

interface AlertDrawerProps {
  alert: AlertItem | null;
  onClose: () => void;
  onUpdated: () => void;
}

export const AlertDrawer: React.FC<AlertDrawerProps> = ({
  alert,
  onClose,
  onUpdated,
}) => {
  const [detail, setDetail] = useState<TransactionDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!alert) return;
    setNotes(alert.reviewer_notes ?? "");
    setError(null);
    setLoadingDetail(true);

    fraudApi
      .getTransactionDetail(alert.trans_num)
      .then((res) => setDetail(res))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoadingDetail(false));
  }, [alert]);

  if (!alert) return null;

  const triggeredRules = alert.alert_reason?.triggered_rules ?? [];

  const handleStatusChange = async (nextStatus: AlertStatus) => {
    setSaving(true);
    setError(null);
    try {
      await fraudApi.updateAlert(alert.alert_id, {
        alert_status: nextStatus,
        reviewer_notes: notes.trim() || undefined,
      });
      onUpdated();
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update alert.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-xl flex-col border-l border-slate-800 bg-[#111827] shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-3">
            <ShieldAlert className="h-5 w-5 text-red-400" />
            <div>
              <h2 className="text-base font-semibold text-slate-100">
                Alert #{alert.alert_id} Investigation
              </h2>
              <p className="font-mono text-xs text-slate-400">{alert.trans_num}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          {error && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-sm text-red-300">
              {error}
            </div>
          )}

          {/* Risk Gauge & Core Summary */}
          <div className="grid grid-cols-1 gap-4 rounded-xl border border-slate-800 bg-[#0B1120] p-4 sm:grid-cols-2">
            <RiskGauge score={Number(alert.risk_score)} level={alert.risk_level} />
            <div className="flex flex-col justify-center space-y-2 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Status</span>
                <StatusBadge status={alert.alert_status} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Risk Tier</span>
                <RiskBadge level={alert.risk_level} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Amount</span>
                <span className="font-mono font-semibold text-slate-100 tabular-nums">
                  {formatUsd(alert.amt)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Category</span>
                <span className="font-mono text-xs text-blue-300">{alert.category}</span>
              </div>
            </div>
          </div>

          {/* Transaction & Card Context */}
          <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-4 text-sm">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <CreditCard className="h-4 w-4 text-blue-400" />
              Transaction & Card Context
            </div>
            <div className="grid grid-cols-2 gap-3 pt-2">
              <div>
                <p className="text-xs text-slate-400">Card Number</p>
                <p className="font-mono text-slate-100">{maskCardNumber(alert.cc_num)}</p>
              </div>
              <div>
                <p className="text-xs text-slate-400">Merchant</p>
                <p className="truncate text-slate-100">{alert.merchant_name}</p>
              </div>
              <div>
                <p className="text-xs text-slate-400">Event Time</p>
                <p className="font-mono text-xs text-slate-200">
                  {new Date(alert.event_time).toLocaleString()}
                </p>
              </div>
              <div>
                <p className="text-xs text-slate-400">Detection Engine</p>
                <p className="text-slate-200">{alert.detection_method}</p>
              </div>
            </div>
          </div>

          {/* Explainable Triggered Rules */}
          <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <AlertTriangle className="h-4 w-4 text-amber-400" />
              Triggered Risk Signals ({triggeredRules.length})
            </div>
            {triggeredRules.length > 0 ? (
              <div className="flex flex-wrap gap-2 pt-1">
                {triggeredRules.map((rule) => (
                  <span
                    key={rule}
                    className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 font-mono text-xs text-amber-300"
                  >
                    {rule}
                  </span>
                ))}
              </div>
            ) : (
              <p className="text-xs text-slate-500">No rule explanations recorded.</p>
            )}
          </div>

          {/* 24-Hour Card Activity History */}
          <div className="space-y-2 rounded-xl border border-slate-800 bg-[#0B1120] p-4">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
              <Clock className="h-4 w-4 text-blue-400" />
              24-Hour Card Activity Timeline
            </div>
            {loadingDetail ? (
              <p className="text-xs text-slate-400">Loading recent card history...</p>
            ) : detail && detail.recent_card_transactions.length > 0 ? (
              <div className="max-h-44 overflow-y-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-800 text-slate-400">
                    <tr>
                      <th className="py-1.5">Time</th>
                      <th className="py-1.5">Category</th>
                      <th className="py-1.5 text-right">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60">
                    {detail.recent_card_transactions.map((tx) => (
                      <tr key={tx.trans_num} className="text-slate-200">
                        <td className="py-1.5 font-mono">
                          {new Date(tx.event_time).toLocaleTimeString()}
                        </td>
                        <td className="py-1.5 font-mono text-blue-300">{tx.category}</td>
                        <td className="py-1.5 text-right font-mono tabular-nums">
                          {formatUsd(tx.amt)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                No additional transactions found in the 24-hour lookback window.
              </p>
            )}
          </div>

          {/* Analyst Review Form */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-[#0B1120] p-4">
            <label
              htmlFor="reviewer-notes"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-400"
            >
              Analyst Reviewer Notes
            </label>
            <textarea
              id="reviewer-notes"
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Document verification call with cardholder, merchant risk, or velocity notes..."
              className="w-full rounded-lg border border-slate-700 bg-[#111827] px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
            <div className="grid grid-cols-3 gap-2 pt-1">
              <button
                type="button"
                disabled={saving}
                onClick={() => handleStatusChange("INVESTIGATING")}
                className="rounded-lg border border-amber-500/40 bg-amber-500/15 px-3 py-2 text-xs font-semibold text-amber-300 hover:bg-amber-500/25 disabled:opacity-50"
              >
                Investigating
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleStatusChange("CONFIRMED_FRAUD")}
                className="rounded-lg border border-red-500/40 bg-red-500/20 px-3 py-2 text-xs font-semibold text-red-300 hover:bg-red-500/30 disabled:opacity-50"
              >
                Confirm Fraud
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleStatusChange("FALSE_POSITIVE")}
                className="flex items-center justify-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                False Positive
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
