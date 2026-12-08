import React from "react";
import type { RiskLevel } from "../types/fraud";

interface RiskGaugeProps {
  score: number;
  level: RiskLevel;
}

const STROKE_COLORS: Record<RiskLevel, string> = {
  LOW: "#10B981",
  MEDIUM: "#F59E0B",
  HIGH: "#EF4444",
};

export const RiskGauge: React.FC<RiskGaugeProps> = ({ score, level }) => {
  const clamped = Math.max(0, Math.min(1, score));
  const pct = Math.round(clamped * 100);
  const radius = 56;
  const circumference = Math.PI * radius;
  const dashOffset = circumference * (1 - clamped);
  const stroke = STROKE_COLORS[level];

  return (
    <div className="flex flex-col items-center justify-center">
      <svg viewBox="0 0 140 84" className="h-28 w-44">
        <path
          d="M 14 72 A 56 56 0 0 1 126 72"
          fill="none"
          stroke="#1F2937"
          strokeWidth="12"
          strokeLinecap="round"
        />
        <path
          d="M 14 72 A 56 56 0 0 1 126 72"
          fill="none"
          stroke={stroke}
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
          className="transition-all duration-500 ease-out"
        />
        <text
          x="70"
          y="60"
          textAnchor="middle"
          className="fill-slate-100 text-2xl font-bold tabular-nums"
        >
          {pct}%
        </text>
        <text
          x="70"
          y="78"
          textAnchor="middle"
          className="fill-slate-400 text-[10px] font-semibold uppercase tracking-widest"
        >
          RISK SCORE
        </text>
      </svg>
    </div>
  );
};
