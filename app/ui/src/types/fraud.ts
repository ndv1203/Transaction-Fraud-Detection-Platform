/** TypeScript contracts mirroring `app/api/schemas.py`. */

export type RiskLevel = "LOW" | "MEDIUM" | "HIGH";

export type AlertStatus =
  | "NEW"
  | "INVESTIGATING"
  | "CONFIRMED_FRAUD"
  | "FALSE_POSITIVE";

export type DetectionMethod = "RULE_BASED" | "ML_MODEL" | "HYBRID";

export interface HealthResponse {
  status: string;
  database_connected: boolean;
  version: string;
}

export interface TransactionScoreRequest {
  trans_num: string;
  cc_num: string;
  merchant: string;
  category: string;
  amt: number | string;
  event_time: string;
  gender?: string;
  city?: string;
  state_code?: string;
  zip?: string;
  lat?: number;
  lon?: number;
  city_pop?: number;
  job?: string;
  dob?: string;
  merch_lat?: number;
  merch_lon?: number;
}

export interface TransactionScoreResponse {
  trans_num: string;
  transaction_id: number | null;
  prediction_id: number | null;
  alert_id: number | null;
  risk_score: string | number;
  risk_level: RiskLevel;
  is_flagged: boolean;
  detection_method: DetectionMethod;
  model_version: string;
  triggered_rules: string[];
  predicted_at: string;
}

export interface RecentCardTransaction {
  transaction_id: number;
  trans_num: string;
  cc_num: string;
  merchant_id?: number;
  category: string;
  amt: string | number;
  event_time: string;
  unix_time: number;
  merch_lat?: string | number | null;
  merch_lon?: string | number | null;
}

export interface TransactionDetailResponse {
  transaction_id: number;
  trans_num: string;
  cc_num: string;
  merchant_name: string;
  category: string;
  amt: string | number;
  event_time: string;
  unix_time: number;
  merch_lat: string | number | null;
  merch_lon: string | number | null;
  processing_status: string;
  recent_card_transactions: RecentCardTransaction[];
}

export interface AlertItem {
  alert_id: number;
  prediction_id: number;
  transaction_id: number;
  trans_num: string;
  cc_num: string;
  merchant_name: string;
  category: string;
  amt: string | number;
  event_time: string;
  risk_score: string | number;
  risk_level: RiskLevel;
  detection_method: string;
  alert_status: AlertStatus;
  alert_reason: {
    triggered_rules?: string[];
    recent_24h_tx_count?: number;
    [key: string]: unknown;
  } | null;
  reviewer_notes: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface AlertListResponse {
  page: number;
  page_size: number;
  count: number;
  items: AlertItem[];
}

export interface AlertUpdateRequest {
  alert_status: AlertStatus;
  reviewer_notes?: string;
}

export interface AlertUpdateResponse {
  alert_id: number;
  alert_status: AlertStatus;
  reviewer_notes: string | null;
}

export interface DashboardOverviewResponse {
  total_transactions: number;
  total_volume_usd: string | number;
  suspicious_transactions: number;
  confirmed_fraud_transactions: number;
  suspicious_amount_usd: string | number;
  confirmed_fraud_amount_usd: string | number;
  suspicious_rate: string | number;
  confirmed_fraud_rate: string | number;
}

export interface CategoryMetricItem {
  category_key: number;
  category_code: string;
  is_online_channel: boolean;
  total_transactions: number;
  avg_amt: string | number;
  median_amt: string | number;
  suspicious_count: number;
  confirmed_fraud_count: number;
  suspicious_rate: string | number;
  confirmed_fraud_rate: string | number;
}

export interface FraudDistributionResponse {
  categories: CategoryMetricItem[];
}
