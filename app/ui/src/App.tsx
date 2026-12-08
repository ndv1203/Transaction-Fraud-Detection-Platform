import React, { useEffect, useState } from "react";
import {
  LayoutDashboard,
  Shield,
  ShieldAlert,
  Zap,
} from "lucide-react";
import { fraudApi } from "./api/client";
import { AlertsPage } from "./pages/AlertsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ScorerPage } from "./pages/ScorerPage";
import type { HealthResponse } from "./types/fraud";

type NavPage = "overview" | "alerts" | "scorer";

export const App: React.FC = () => {
  const [activePage, setActivePage] = useState<NavPage>("overview");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);

  useEffect(() => {
    let mounted = true;
    const checkHealth = async () => {
      try {
        const res = await fraudApi.getHealth();
        if (mounted) {
          setHealth(res);
          setHealthError(false);
        }
      } catch {
        if (mounted) {
          setHealth(null);
          setHealthError(true);
        }
      }
    };

    void checkHealth();
    const timer = window.setInterval(() => void checkHealth(), 15000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, []);

  const navItems: Array<{
    id: NavPage;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
  }> = [
    { id: "overview", label: "Executive Overview", icon: LayoutDashboard },
    { id: "alerts", label: "Fraud Alerts", icon: ShieldAlert },
    { id: "scorer", label: "Live Scorer", icon: Zap },
  ];

  const isHealthy = health?.database_connected === true && !healthError;

  return (
    <div className="flex min-h-screen bg-[#0B1120] text-slate-100">
      {/* Sidebar */}
      <aside className="flex w-60 shrink-0 flex-col border-r border-slate-800 bg-[#111827]">
        <div className="flex items-center gap-2.5 border-b border-slate-800 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-600/20 text-blue-400">
            <Shield className="h-5 w-5" />
          </div>
          <div>
            <p className="text-sm font-bold tracking-tight text-slate-100">
              FraudGuard SOC
            </p>
            <p className="text-[11px] text-slate-400">Sparkov ML Platform</p>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActivePage(item.id)}
                className={`flex w-full items-center gap-3 rounded-lg px-3.5 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-blue-600/15 text-blue-400"
                    : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-100"
                }`}
              >
                <Icon className="h-4 w-4" />
                {item.label}
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4 text-xs text-slate-500">
          <p className="font-mono">API v{health?.version ?? "0.1.0"}</p>
          <p className="mt-0.5">PostgreSQL 3-Tier Engine</p>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex items-center justify-between border-b border-slate-800 bg-[#111827]/70 px-8 py-3.5 backdrop-blur">
          <p className="text-xs font-medium uppercase tracking-widest text-slate-400">
            Transaction Fraud Detection Platform
          </p>
          <div className="flex items-center gap-2 rounded-full border border-slate-800 bg-[#0B1120] px-3 py-1 text-xs">
            <span
              className={`h-2 w-2 rounded-full ${
                isHealthy ? "bg-emerald-400" : "bg-red-400"
              }`}
            />
            <span className={isHealthy ? "text-emerald-300" : "text-red-300"}>
              {isHealthy
                ? "API & PostgreSQL Connected"
                : healthError
                  ? "API Offline"
                  : "DB Degraded"}
            </span>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-8">
          <div className="mx-auto max-w-7xl">
            {activePage === "overview" && <OverviewPage />}
            {activePage === "alerts" && <AlertsPage />}
            {activePage === "scorer" && <ScorerPage />}
          </div>
        </main>
      </div>
    </div>
  );
};

export default App;
