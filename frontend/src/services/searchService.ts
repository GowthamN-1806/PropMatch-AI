import { apiClient } from "./apiClient";
import type {
  HybridSearchRequest,
  HybridSearchResponse,
} from "../types/search";

export async function runHybridSearch(
  payload: HybridSearchRequest,
): Promise<HybridSearchResponse> {
  const response = await apiClient.post<HybridSearchResponse>(
    "/api/search",
    payload,
  );
  return response.data;
}
