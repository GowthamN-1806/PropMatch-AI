import { apiClient } from "./apiClient";
import type {
  CommunityListResponse,
  FurnishingStatus,
  LeaseDurationType,
  ListingPurpose,
  PaymentFrequency,
  Property,
  PropertyListResponse,
} from "../types/property";

export interface ListPropertiesParams {
  page?: number;
  page_size?: number;
  listing_purpose?: ListingPurpose | "all";
  community?: string;
  property_type?: string;
  min_price?: number;
  max_price?: number;
  min_monthly_rent?: number;
  max_monthly_rent?: number;
  min_annual_rent?: number;
  max_annual_rent?: number;
  lease_duration_type?: LeaseDurationType;
  furnishing_status?: FurnishingStatus;
  payment_frequency?: PaymentFrequency;
  bedrooms?: number;
  bathrooms?: number;
}

export async function listProperties(
  params: ListPropertiesParams = {},
): Promise<PropertyListResponse> {
  const response = await apiClient.get<PropertyListResponse>("/api/properties", {
    params,
  });
  return response.data;
}

export async function getPropertyById(propertyId: string): Promise<Property> {
  const response = await apiClient.get<Property>(
    `/api/properties/${encodeURIComponent(propertyId)}`,
  );
  return response.data;
}

export async function listCommunities(
  listingPurpose?: ListingPurpose,
): Promise<CommunityListResponse> {
  const response = await apiClient.get<CommunityListResponse>("/api/communities", {
    params: listingPurpose ? { listing_purpose: listingPurpose } : undefined,
  });
  return response.data;
}

export async function fetchAllPortfolioProperties(
  listingPurpose?: ListingPurpose,
): Promise<Property[]> {
  const firstPage = await listProperties({
    page: 1,
    page_size: 100,
    listing_purpose: listingPurpose ?? "all",
  });
  if (firstPage.total_pages <= 1) {
    return firstPage.items;
  }
  const restPromises: Array<Promise<PropertyListResponse>> = [];
  for (let page = 2; page <= firstPage.total_pages; page += 1) {
    restPromises.push(
      listProperties({
        page,
        page_size: 100,
        listing_purpose: listingPurpose ?? "all",
      }),
    );
  }
  const restPages = await Promise.all(restPromises);
  return [
    ...firstPage.items,
    ...restPages.flatMap((pageData) => pageData.items),
  ];
}
