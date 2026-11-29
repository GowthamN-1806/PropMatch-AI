import { apiClient } from "./apiClient";
import type { ListingPurpose } from "../types/property";
import type { PersonalizedRecommendationsResponse } from "../types/recommendation";

export async function getPersonalizedRecommendations(
  userId: string,
  topK = 12,
  listingPurpose?: ListingPurpose,
): Promise<PersonalizedRecommendationsResponse> {
  const response = await apiClient.get<PersonalizedRecommendationsResponse>(
    "/api/recommendations/personalized",
    {
      params: {
        user_id: userId,
        top_k: topK,
        ...(listingPurpose ? { listing_purpose: listingPurpose } : {}),
      },
    },
  );
  return response.data;
}
