import { apiClient } from "./apiClient";
import type { HealthResponse } from "../types/health";

export async function fetchHealthStatus(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>("/api/health");
  return response.data;
}
