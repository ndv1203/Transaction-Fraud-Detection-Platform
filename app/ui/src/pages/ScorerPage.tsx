import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, Play, Sparkles } from "lucide-react";
import { fraudApi } from "../api/client";
import { RiskBadge } from "../components/Badges";
import { RiskGauge } from "../components/RiskGauge";
import type {
  TransactionScoreRequest,
  TransactionScoreResponse,
} from "../types/fraud";

const CATEGORIES = [
  "shopping_net",
  "misc_net",
  "grocery_pos",
  "shopping_pos",
  "gas_transport",
  "grocery_net",
  "entertainment",
  "food_dining",
  "home",
  "travel",
  "personal_care",
  "health_fitness",
  "kids_pets",
  "misc_pos",
];

function makeTxId(prefix: string): string {
  return `${prefix}_${Date.now().toString(36)}`;
}

const PRESETS: Record<string, () => TransactionScoreRequest> = {
  legit: () => ({
    trans_num: makeTxId("tx_legit"),
    cc_num: "4532889012345678",
    merchant: "fraud_Grocery_Mart",
    category: "grocery_pos",
    amt: 48.5,
    event_time: "2026-12-08T14:20:00Z",
    state_code: "TX",
    city: "Austin",
    lat: 30.2672,
    lon: -97.7431,
    merch_lat: 30.281,
    merch_lon: -97.735,
  }),
  nightOnlineFraud: () => ({
    trans_num: makeTxId("tx_fraud_net"),
    cc_num: "4532889012345678",
    merchant: "fraud_Rippin_Online_Electronics",
    category: "shopping_net",
    amt: 995.5,
    event_time: "2026-12-08T23:42:00Z",
    state_code: "NY",
    city: "New York",
    lat: 40.7128,
    lon: -74.006,
    merch_lat: 40.821,
    merch_lon: -73.951,
  }),
  cardTesting: () => ({
    trans_num: makeTxId("tx_card_test"),
    cc_num: "5412753498761234",
    merchant: "fraud_AutoGas_Station",
    category: "gas_transport",
    amt: 10.25,
    event_time: "2026-12-08T02:15:00Z",
    state_code: "CA",
    city: "Los Angeles",
    lat: 34.0522,
    lon: -118.2437,
    merch_lat: 34.12,
    merch_lon: -118.31,
  }),
};

export const ScorerPage: React.FC = () => {
  const [form, setForm] = useState<TransactionScoreRequest>(PRESETS.nightOnlineFraud());
  const [result, setResult] = useState<TransactionScoreResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const scored = await fraudApi.scoreTransaction(form);
      setResult(scored);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scoring request failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">
          Real-time Transaction Scorer
        </h1>
        <p className="text-sm text-slate-400">
          Simulate incoming Sparkov transactions against{" "}
          <code className="font-mono text-blue-300">POST /api/v1/fraud/score</code> and
          inspect live risk explanations.
        </p>
      </div>

      {/* Quick Presets */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
          <Sparkles className="h-3.5 w-3.5 text-blue-400" />
          Presets:
        </span>
        <button
          type="button"
          onClick={() => {
            setForm(PRESETS.legit());
            setResult(null);
          }}
          className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/20"
        >
          Normal Grocery ($48.50)
        </button>
        <button
          type="button"
          onClick={() => {
            setForm(PRESETS.nightOnlineFraud());
            setResult(null);
          }}
          className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-1.5 text-xs font-medium text-red-300 hover:bg-red-500/20"
        >
          High-Value Online Night ($995.50)
        </button>
        <button
          type="button"
          onClick={() => {
            setForm(PRESETS.cardTesting());
            setResult(null);
          }}
          className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/20"
        >
          Card Testing Gas ($10.25 at 02:15)
        </button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        {/* Form */}
        <form
          onSubmit={handleSubmit}
          className="space-y-4 rounded-xl border border-slate-800 bg-[#111827] p-6 lg:col-span-3"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                Transaction ID (trans_num)
              </label>
              <input
                type="text"
                required
                value={form.trans_num}
                onChange={(e) => setForm({ ...form, trans_num: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 font-mono text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                Card Number (cc_num)
              </label>
              <input
                type="text"
                required
                value={form.cc_num}
                onChange={(e) => setForm({ ...form, cc_num: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 font-mono text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                Merchant Name
              </label>
              <input
                type="text"
                required
                value={form.merchant}
                onChange={(e) => setForm({ ...form, merchant: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                Spending Category
              </label>
              <select
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 font-mono text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              >
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                Amount (USD)
              </label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                required
                value={form.amt}
                onChange={(e) => setForm({ ...form, amt: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 font-mono text-sm text-slate-100 tabular-nums focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                Event Timestamp (ISO-8601 UTC)
              </label>
              <input
                type="text"
                required
                value={form.event_time}
                onChange={(e) => setForm({ ...form, event_time: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 font-mono text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                State Code
              </label>
              <input
                type="text"
                value={form.state_code ?? ""}
                onChange={(e) => setForm({ ...form, state_code: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 font-mono text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-400">
                City
              </label>
              <input
                type="text"
                value={form.city ?? ""}
                onChange={(e) => setForm({ ...form, city: e.target.value })}
                className="w-full rounded-lg border border-slate-700 bg-[#0B1120] px-3 py-2 text-sm text-slate-100 focus:border-blue-500 focus:outline-none"
              />
            </div>
          </div>

          {error && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-xs text-red-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-blue-500 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {submitting ? "Scoring Transaction..." : "Score Transaction"}
          </button>
        </form>

        {/* Live Result Panel */}
        <div className="flex flex-col justify-between rounded-xl border border-slate-800 bg-[#111827] p-6 lg:col-span-2">
          <div>
            <h2 className="text-base font-semibold text-slate-100">
              Scoring Result & Explanation
            </h2>
            <p className="text-xs text-slate-400">
              Evaluated in real time and persisted to PostgreSQL.
            </p>
          </div>

          {result ? (
            <div className="my-4 space-y-5">
              <RiskGauge
                score={Number(result.risk_score)}
                level={result.risk_level}
              />

              <div className="space-y-2 rounded-lg border border-slate-800 bg-[#0B1120] p-4 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Decision</span>
                  {result.is_flagged ? (
                    <span className="inline-flex items-center gap-1 font-semibold text-red-400">
                      <AlertTriangle className="h-4 w-4" />
                      FLAGGED ALERT
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-400">
                      <CheckCircle2 className="h-4 w-4" />
                      APPROVED
                    </span>
                  )}
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Risk Tier</span>
                  <RiskBadge level={result.risk_level} />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Model Version</span>
                  <span className="font-mono text-xs text-slate-200">
                    {result.model_version}
                  </span>
                </div>
                {result.alert_id !== null && (
                  <div className="flex items-center justify-between">
                    <span className="text-slate-400">Created Alert ID</span>
                    <span className="font-mono text-xs font-semibold text-blue-300">
                      #{result.alert_id}
                    </span>
                  </div>
                )}
              </div>

              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Triggered Rules ({result.triggered_rules.length})
                </p>
                {result.triggered_rules.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5">
                    {result.triggered_rules.map((rule) => (
                      <span
                        key={rule}
                        className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-1 font-mono text-xs text-amber-300"
                      >
                        {rule}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">
                    No high-risk rules triggered.
                  </p>
                )}
              </div>
            </div>
          ) : (
            <div className="my-10 flex flex-col items-center justify-center rounded-lg border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500">
              Select a preset or fill in transaction fields, then click{" "}
              <strong className="mt-1 text-slate-300">Score Transaction</strong>.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
