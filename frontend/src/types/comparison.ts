export interface PropertyCompareRequest {
  property_ids: string[];
  search_id?: string | null;
}

export interface ComparisonPropertyItem {
  id: string;
  title: string;
  community: string;
  property_type: string;
  bedrooms: number | null;
  price_aed: number | null;
  price_per_sqft: number | null;
  size_sqft: number | null;
  metro_distance_m: number | null;
  rental_yield: number | null;
  estimated_annual_rent: number | null;
  noise_level: string | null;
  nearby_facilities: string[];
  recommendation_score: number | null;
}

export interface ComparisonWinners {
  best_value: string[];
  best_yield: string[];
  closest_to_metro: string[];
  quietest: string[];
}

export interface PropertyCompareResponse {
  search_id: string | null;
  properties: ComparisonPropertyItem[];
  winners: ComparisonWinners;
  verdict: string;
}
