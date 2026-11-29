export interface PropertyCompareRequest {
  property_ids: string[];
  search_id?: string | null;
}

export interface ComparisonPropertyItem {
  id: string;
  listing_purpose?: "buy" | "rent" | string | null;
  title: string;
  community: string;
  location?: string | null;
  property_type: string;
  bedrooms: number | null;
  bathrooms?: number | null;
  price_aed: number | null;
  monthly_rent?: number | null;
  annual_rent?: number | null;
  price_per_sqft: number | null;
  size_sqft: number | null;
  metro_distance_m: number | null;
  rental_yield: number | null;
  estimated_annual_rent: number | null;
  service_charge?: number | null;
  lease_duration_type?: string | null;
  minimum_lease_months?: number | null;
  maximum_lease_months?: number | null;
  furnishing_status?: string | null;
  payment_frequency?: string | null;
  noise_level: string | null;
  nearby_facilities: string[];
  property_image?: string | null;
  recommendation_score: number | null;
}

export interface ComparisonWinners {
  best_value: string[];
  best_yield: string[];
  closest_to_metro: string[];
  quietest: string[];
  lowest_monthly_rent?: string[];
  lowest_annual_rent?: string[];
}

export interface PropertyCompareResponse {
  search_id: string | null;
  properties: ComparisonPropertyItem[];
  winners: ComparisonWinners;
  verdict: string;
}
