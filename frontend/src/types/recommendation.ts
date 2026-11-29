import type { Property } from "./property";

export interface PersonalizedItem {
  property: Property;
  personalization_score: number;
  match_percentage: number;
  explanation: string;
}

export interface PersonalizedRecommendationsResponse {
  user_id: string;
  is_cold_start: boolean;
  liked_count: number;
  disliked_count: number;
  saved_count: number;
  excluded_disliked_ids: string[];
  recommendations: PersonalizedItem[];
  total_recommendations: number;
}
