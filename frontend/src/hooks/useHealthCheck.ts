import { useQuery } from "@tanstack/react-query";
import { fetchHealthStatus } from "../services/healthService";
import type { HealthResponse } from "../types/health";

export function useHealthCheck() {
  return useQuery<HealthResponse>({
    queryKey: ["health-check"],
    queryFn: fetchHealthStatus,
    retry: 1,
    refetchOnWindowFocus: false,
    staleTime: 15_000,
  });
}
