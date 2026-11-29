import type {
  FurnishingStatus,
  LeaseDurationType,
  ListingPurpose,
  PaymentFrequency,
  Property,
} from "./property";

export interface ExtractedPreferences {
  listing_purpose?: ListingPurpose;

  // Buy budget
  budget_min: number | null;
  budget_max: number | null;

  // Rental budget & lease
  rental_budget_period?: "monthly" | "annual" | null;
  monthly_budget_min?: number | null;
  monthly_budget_max?: number | null;
  annual_budget_min?: number | null;
  annual_budget_max?: number | null;
  lease_duration_type?: LeaseDurationType | null;
  minimum_lease_months?: number | null;
  maximum_lease_months?: number | null;
  furnishing_status?: FurnishingStatus | null;
  payment_frequency?: PaymentFrequency | null;

  // Shared attributes
  bedrooms: number | null;
  property_type: string | null;
  communities: string[];
  max_metro_distance_m: number | null;
  preferred_noise_level: string | null;
  lifestyle_tags: string[];
  preferred_yield: number | null;
  must_have: string[];
  nice_to_have: string[];
  high_priority: string[];
  soft_preference_text: string | null;
  residual_intent: string | null;
}

export interface ScoreThresholdMetadata {
  threshold_enabled: boolean;
  min_score: number | null;
  filtered_out_count: number;
  filtered_out_ids: string[];
}

export interface RankedPropertyResult {
  property: Property;
  final_score: number;
  match_percentage: number;
  component_scores: Record<string, number>;
  active_weights: Record<string, number>;
  weighted_contributions: Record<string, number>;
  positive_reasons: string[];
  cautions: string[];
}

export interface RelaxedConstraintRecord {
  step?: number;
  constraint: string;
  original: unknown;
  relaxed_to: unknown;
  reason?: string;
}

export interface TokenUsage {
  prompt_tokens: number | null;
  candidate_tokens: number | null;
  total_tokens: number | null;
}

export interface HybridSearchRequest {
  query: string;
  listing_purpose?: ListingPurpose;
  user_id?: string | null;
  top_k?: number;
  min_score?: number | null;
  enhance_explanations?: boolean;
}

export interface HybridSearchResponse {
  search_id: string;
  query: string;
  listing_purpose?: ListingPurpose;
  preferences: ExtractedPreferences;
  extraction_source: "gemini" | "fallback";
  applied_filters: Record<string, unknown>;
  relaxed_filters: RelaxedConstraintRecord[];
  active_weights: Record<string, number>;
  threshold_metadata: ScoreThresholdMetadata;
  results: RankedPropertyResult[];
  total_results: number;
  latency_ms: number;
  warnings: string[];
  repairs: string[];
  token_usage: TokenUsage | null;
}
