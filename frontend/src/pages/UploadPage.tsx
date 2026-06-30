import { FormEvent, useState } from "react";

import { uploadJob } from "../api/client";

interface UploadPageProps {
  onUploadSuccess: (jobId: string) => void;
}

export function UploadPage({ onUploadSuccess }: UploadPageProps) {
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();

    if (!file) {
      setError("Please select a CSV file.");
      return;
    }

    setUploading(true);
    setError(null);

    try {
      const response = await uploadJob(file);
      setJobId(response.job_id);
      onUploadSuccess(response.job_id);
    } catch (uploadError) {
      setJobId(null);
      setError(getErrorMessage(uploadError, "Upload failed."));
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="page">
      <header className="page-header">
        <h1>Upload Transactions</h1>
        <p className="subtitle">Upload a CSV file to start the processing pipeline.</p>
      </header>

      <form className="panel upload-form" onSubmit={handleSubmit}>
        <label htmlFor="csv-file">CSV file</label>
        <input
          id="csv-file"
          type="file"
          accept=".csv,text/csv"
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null);
            setError(null);
          }}
        />

        <button type="submit" disabled={uploading || !file}>
          {uploading ? "Uploading…" : "Upload"}
        </button>
      </form>

      {jobId && (
        <p className="success">
          Job created. Job ID: <code>{jobId}</code>
        </p>
      )}

      {error && <p className="error">{error}</p>}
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
