import { useEffect, useState } from "react";

import { getJobResults, getJobStatus } from "../api/client";
import type { JobResults, JobStatus } from "../types";
import { formatAmount, formatDateTime } from "../utils/format";

interface JobStatusPageProps {
  jobId: string;
  onUploadAnother: () => void;
}

const POLL_INTERVAL_MS = 2500;

export function JobStatusPage({ jobId, onUploadAnother }: JobStatusPageProps) {
  const [status, setStatus] = useState<JobStatus | null>(null);
  const [results, setResults] = useState<JobResults | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingResults, setLoadingResults] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let intervalId: number | undefined;
    let resultsLoaded = false;

    const stopPolling = () => {
      if (intervalId !== undefined) {
        window.clearInterval(intervalId);
        intervalId = undefined;
      }
    };

    const loadResults = async () => {
      if (resultsLoaded || cancelled) {
        return;
      }

      resultsLoaded = true;
      setLoadingResults(true);

      try {
        const nextResults = await getJobResults(jobId);
        if (!cancelled) {
          setResults(nextResults);
        }
      } catch (resultsError) {
        resultsLoaded = false;
        if (!cancelled) {
          setError(getErrorMessage(resultsError, "Failed to load job results."));
        }
      } finally {
        if (!cancelled) {
          setLoadingResults(false);
        }
      }
    };

    const pollStatus = async () => {
      try {
        const nextStatus = await getJobStatus(jobId);
        if (cancelled) {
          return;
        }

        setStatus(nextStatus);
        setError(null);

        if (nextStatus.status === "completed") {
          stopPolling();
          await loadResults();
        } else if (nextStatus.status === "failed") {
          stopPolling();
        }
      } catch (pollError) {
        if (!cancelled) {
          setError(getErrorMessage(pollError, "Failed to load job status."));
        }
      }
    };

    void pollStatus();
    intervalId = window.setInterval(() => {
      void pollStatus();
    }, POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      stopPolling();
    };
  }, [jobId]);

  return (
    <div className="page">
      <header className="page-header">
        <h1>Job Status</h1>
        <button type="button" className="link-button" onClick={onUploadAnother}>
          Upload another file
        </button>
      </header>

      {error && <p className="error">{error}</p>}

      {!status && !error && <p>Loading job status…</p>}

      {status && (
        <section className="panel">
          <dl className="status-grid">
            <div>
              <dt>Job ID</dt>
              <dd>{status.job_id}</dd>
            </div>
            <div>
              <dt>Filename</dt>
              <dd>{status.filename}</dd>
            </div>
            <div>
              <dt>Status</dt>
              <dd>
                <span className={`status-badge status-${status.status}`}>{status.status}</span>
              </dd>
            </div>
            <div>
              <dt>Raw row count</dt>
              <dd>{status.row_count_raw ?? "—"}</dd>
            </div>
            <div>
              <dt>Clean row count</dt>
              <dd>{status.row_count_clean ?? "—"}</dd>
            </div>
            <div>
              <dt>Created time</dt>
              <dd>{formatDateTime(status.created_at)}</dd>
            </div>
            <div>
              <dt>Completed time</dt>
              <dd>{formatDateTime(status.completed_at)}</dd>
            </div>
          </dl>

          {status.error_message && (
            <p className="error">Error: {status.error_message}</p>
          )}
        </section>
      )}

      {loadingResults && <p>Loading results…</p>}

      {results && (
        <section className="panel">
          <h2>Results</h2>

          <div className="summary-grid">
            <div>
              <h3>Narrative summary</h3>
              <p>{results.summary.narrative ?? "—"}</p>
            </div>
            <div>
              <h3>Risk level</h3>
              <p>{results.summary.risk_level ?? "—"}</p>
            </div>
            <div>
              <h3>Total INR spend</h3>
              <p>{formatAmount(results.summary.total_spend_inr)}</p>
            </div>
            <div>
              <h3>Total USD spend</h3>
              <p>{formatAmount(results.summary.total_spend_usd)}</p>
            </div>
            <div>
              <h3>Anomaly count</h3>
              <p>{results.summary.anomaly_count ?? 0}</p>
            </div>
          </div>

          <h3>Transactions</h3>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Transaction ID</th>
                  <th>Merchant</th>
                  <th>Amount</th>
                  <th>Currency</th>
                  <th>Category</th>
                  <th>Anomaly</th>
                </tr>
              </thead>
              <tbody>
                {results.transactions.map((transaction) => (
                  <tr
                    key={transaction.id}
                    className={transaction.is_anomaly ? "anomaly-row" : undefined}
                  >
                    <td>{transaction.txn_id ?? "—"}</td>
                    <td>{transaction.merchant ?? "—"}</td>
                    <td>{formatAmount(transaction.amount)}</td>
                    <td>{transaction.currency ?? "—"}</td>
                    <td>{transaction.category ?? "—"}</td>
                    <td>{transaction.is_anomaly ? "Yes" : "No"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
}

function getErrorMessage(error: unknown, fallback: string): string {
  if (typeof error === "object" && error !== null && "response" in error) {
    const response = (error as { response?: { data?: { detail?: string } } }).response;
    if (response?.data?.detail) {
      return response.data.detail;
    }
  }

  if (error instanceof Error) {
    return error.message;
  }

  return fallback;
}
