export interface JobUploadResponse {
  job_id: string;
  status: string;
}

export interface JobSummary {
  id: string;
  job_id: string;
  total_spend_inr: number | string | null;
  total_spend_usd: number | string | null;
  top_merchants: unknown;
  anomaly_count: number | null;
  narrative: string | null;
  risk_level: string | null;
}

export interface JobStatus {
  job_id: string;
  status: string;
  filename: string;
  row_count_raw: number | null;
  row_count_clean: number | null;
  created_at: string;
  completed_at: string | null;
  error_message: string | null;
  summary: JobSummary | null;
}

export interface Transaction {
  id: string;
  job_id: string;
  txn_id: string | null;
  merchant: string | null;
  amount: number | string | null;
  currency: string | null;
  category: string | null;
  is_anomaly: boolean;
}

export interface JobResults {
  job_id: string;
  summary: JobSummary;
  transactions: Transaction[];
  anomalies: Transaction[];
  category_spend: Record<string, number>;
}
