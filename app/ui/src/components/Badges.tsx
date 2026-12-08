import React from "react";
import type { AlertStatus, RiskLevel } from "../types/fraud";

const RISK_STYLES: Record<RiskLevel, string> = {
  LOW: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  MEDIUM: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  HIGH: "bg-red-500/15 text-red-400 border-red-500/30",
};

const STATUS_STYLES: Record<AlertStatus, string> = {
  NEW: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  INVESTIGATING: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  CONFIRMED_FRAUD: "bg-red-500/15 text-red-400 border-red-500/30",
  FALSE_POSITIVE: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
};

export const RiskBadge: React.FC<{ level: RiskLevel }> = ({ level }) => (
  <span
    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${RISK_STYLES[level]}`}
  >
    {level}
  </span>
);

export const StatusBadge: React.FC<{ status: AlertStatus }> = ({ status }) => (
  <span
    className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_STYLES[status]}`}
  >
    {status.replace("_", " ")}
  </span>
);
