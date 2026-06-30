import axios from "axios";

import type { JobResults, JobStatus, JobUploadResponse } from "./types";

const api = axios.create({
  baseURL: "",
});

export async function uploadJob(file: File): Promise<JobUploadResponse> {
  const formData = new FormData();
  formData.append("file", file);

  const response = await api.post<JobUploadResponse>("/jobs/upload", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });

  return response.data;
}

export async function getJobStatus(jobId: string): Promise<JobStatus> {
  const response = await api.get<JobStatus>(`/jobs/${jobId}/status`);
  return response.data;
}

export async function getJobResults(jobId: string): Promise<JobResults> {
  const response = await api.get<JobResults>(`/jobs/${jobId}/results`);
  return response.data;
}
