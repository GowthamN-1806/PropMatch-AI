export interface Property {
  id: string;
  title: string;
  community: string;
  location: string;
  property_type: string;
  bedrooms: number;
  bathrooms: number;
  price_aed: number;
  size_sqft: number;
  metro_distance_m: number;
  nearby_facilities: string[];
  lifestyle_description: string;
  noise_level: string;
  rental_yield: number;
  estimated_annual_rent: number;
  service_charge: number;
  investment_category: string;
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
