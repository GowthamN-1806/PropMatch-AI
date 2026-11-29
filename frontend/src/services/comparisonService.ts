import { apiClient } from "./apiClient";
import type {
  PropertyCompareRequest,
  PropertyCompareResponse,
} from "../types/comparison";

export async function compareProperties(
  payload: PropertyCompareRequest,
): Promise<PropertyCompareResponse> {
  const response = await apiClient.post<PropertyCompareResponse>(
    "/api/properties/compare",
    payload,
  );
  return response.data;
}
