import { apiClient } from "./apiClient";
import type { PersonalizedRecommendationsResponse } from "../types/recommendation";

export async function getPersonalizedRecommendations(
  userId: string,
  topK = 12,
): Promise<PersonalizedRecommendationsResponse> {
  const response = await apiClient.get<PersonalizedRecommendationsResponse>(
    "/api/recommendations/personalized",
    {
      params: {
        user_id: userId,
        top_k: topK,
      },
    },
  );
  return response.data;
}
