/** Typed REST API client communicating with the FastAPI backend. */

import type {
  AlertListResponse,
  AlertStatus,
  AlertUpdateRequest,
  AlertUpdateResponse,
  DashboardOverviewResponse,
  FraudDistributionResponse,
  HealthResponse,
  TransactionDetailResponse,
  TransactionScoreRequest,
  TransactionScoreResponse,
} from "../types/fraud";

const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let message = `HTTP ${response.status} ${response.statusText}`;
    try {
      const errBody = await response.json();
      if (typeof errBody?.detail === "string") {
        message = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        message = errBody.detail
          .map((d: { loc?: string[]; msg?: string }) =>
            d.loc ? `${d.loc.join(".")}: ${d.msg}` : d.msg
          )
          .join("; ");
      }
    } catch {
      // Preserve fallback HTTP status message if response body is not JSON.
    }
    throw new Error(message);
  }

  return (await response.json()) as T;
}

export const fraudApi = {
  getHealth: (): Promise<HealthResponse> => requestJson<HealthResponse>("/health"),

  getDashboardOverview: (days = 30): Promise<DashboardOverviewResponse> =>
    requestJson<DashboardOverviewResponse>(`/api/v1/dashboard/overview?days=${days}`),

  getFraudDistribution: (): Promise<FraudDistributionResponse> =>
    requestJson<FraudDistributionResponse>("/api/v1/dashboard/fraud/distribution"),

  listAlerts: (params: {
    alert_status?: AlertStatus | "ALL";
    page?: number;
    page_size?: number;
  }): Promise<AlertListResponse> => {
    const query = new URLSearchParams();
    if (params.alert_status && params.alert_status !== "ALL") {
      query.set("alert_status", params.alert_status);
    }
    query.set("page", String(params.page ?? 1));
    query.set("page_size", String(params.page_size ?? 25));
    return requestJson<AlertListResponse>(`/api/v1/fraud/alerts?${query.toString()}`);
  },

  updateAlert: (
    alertId: number,
    payload: AlertUpdateRequest
  ): Promise<AlertUpdateResponse> =>
    requestJson<AlertUpdateResponse>(`/api/v1/fraud/alerts/${alertId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getTransactionDetail: (transNum: string): Promise<TransactionDetailResponse> =>
    requestJson<TransactionDetailResponse>(
      `/api/v1/transactions/${encodeURIComponent(transNum)}`
    ),

  scoreTransaction: (
    payload: TransactionScoreRequest
  ): Promise<TransactionScoreResponse> =>
    requestJson<TransactionScoreResponse>("/api/v1/fraud/score", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

/** Mask a credit card number for safe SOC analyst display. */
export function maskCardNumber(ccNum: string): string {
  const digits = ccNum.replace(/\s+/g, "");
  if (digits.length <= 8) return digits;
  return `${digits.slice(0, 4)} •••• •••• ${digits.slice(-4)}`;
}

/** Format numeric or string USD amounts with tabular precision. */
export function formatUsd(value: string | number): string {
  const num = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(num)) return "$0.00";
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

/** Format a decimal rate (0.0175) as a percentage string ("1.75%"). */
export function formatPct(rate: string | number): string {
  const num = typeof rate === "number" ? rate : Number(rate);
  if (Number.isNaN(num)) return "0.00%";
  return `${(num * 100).toFixed(2)}%`;
}
