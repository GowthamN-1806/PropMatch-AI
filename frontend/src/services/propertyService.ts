import { apiClient } from "./apiClient";
import type {
  CommunityListResponse,
  Property,
  PropertyListResponse,
} from "../types/property";

export interface ListPropertiesParams {
  page?: number;
  page_size?: number;
  community?: string;
  property_type?: string;
  min_price?: number;
  max_price?: number;
  bedrooms?: number;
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

export async function listCommunities(): Promise<CommunityListResponse> {
  const response =
    await apiClient.get<CommunityListResponse>("/api/communities");
  return response.data;
}

export async function fetchAllPortfolioProperties(): Promise<Property[]> {
  const firstPage = await listProperties({ page: 1, page_size: 100 });
  if (firstPage.total_pages <= 1) {
    return firstPage.items;
  }
  const restPromises: Array<Promise<PropertyListResponse>> = [];
  for (let page = 2; page <= firstPage.total_pages; page += 1) {
    restPromises.push(listProperties({ page, page_size: 100 }));
  }
  const restPages = await Promise.all(restPromises);
  return [
    ...firstPage.items,
    ...restPages.flatMap((pageData) => pageData.items),
  ];
}
