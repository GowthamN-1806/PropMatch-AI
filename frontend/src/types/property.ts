export type ListingPurpose = "buy" | "rent";
export type LeaseDurationType = "short_term" | "long_term" | "flexible";
export type FurnishingStatus = "furnished" | "semi_furnished" | "unfurnished";
export type PaymentFrequency = "monthly" | "quarterly" | "semi_annual" | "annual";

export interface Property {
  id: string;
  listing_purpose?: ListingPurpose;
  title: string;
  community: string;
  location: string;
  property_type: string;
  bedrooms: number;
  bathrooms: number;
  price_aed: number | null;
  size_sqft: number;
  metro_distance_m: number;
  nearby_facilities: string[];
  lifestyle_description: string;
  noise_level: string;

  // Buy financials
  rental_yield: number | null;
  estimated_annual_rent: number | null;
  service_charge: number | null;
  investment_category: string | null;

  // Rental attributes
  monthly_rent?: number | null;
  annual_rent?: number | null;
  lease_duration_type?: LeaseDurationType | null;
  minimum_lease_months?: number | null;
  maximum_lease_months?: number | null;
  furnishing_status?: FurnishingStatus | null;
  payment_frequency?: PaymentFrequency | null;

  property_image: string | null;
  is_demo_data: boolean;
  created_at: string;
  updated_at: string;
}

export interface PropertyListResponse {
  items: Property[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CommunityCount {
  community: string;
  property_count: number;
}

export interface CommunityListResponse {
  communities: CommunityCount[];
  total_communities: number;
  total_properties: number;
}
