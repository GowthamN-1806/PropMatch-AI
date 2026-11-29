import { apiClient } from "./apiClient";
import type {
  AuthSessionResponse,
  CustomerProfile,
  EmailDeliveryResponse,
  MagicLinkResponse,
  UnsubscribeResponse,
  UpdateCustomerPreferencesPayload,
} from "../types/auth";

function authHeaders(token: string) {
  return { Authorization: `Bearer ${token}` };
}

export async function requestMagicLink(payload: {
  email: string;
  display_name?: string;
  redirect_to?: string;
}): Promise<MagicLinkResponse> {
  const { data } = await apiClient.post<MagicLinkResponse>("/api/auth/magic-link", payload);
  return data;
}

export async function verifyMagicLink(payload: {
  token?: string;
  supabase_access_token?: string;
  anonymous_user_id?: string | null;
  local_saved_property_ids?: string[];
}): Promise<AuthSessionResponse> {
  const { data } = await apiClient.post<AuthSessionResponse>("/api/auth/verify", payload);
  return data;
}

export async function fetchCurrentCustomer(token: string): Promise<CustomerProfile> {
  const { data } = await apiClient.get<CustomerProfile>("/api/auth/me", {
    headers: authHeaders(token),
  });
  return data;
}

export async function signOutCustomer(token: string): Promise<void> {
  await apiClient.post("/api/auth/signout", {}, { headers: authHeaders(token) });
}

export async function updateCustomerPreferences(
  token: string,
  payload: UpdateCustomerPreferencesPayload,
): Promise<CustomerProfile> {
  const { data } = await apiClient.put<CustomerProfile>("/api/auth/preferences", payload, {
    headers: authHeaders(token),
  });
  return data;
}

export async function migrateLocalCustomerData(
  token: string,
  payload: { anonymous_user_id?: string | null; local_saved_property_ids: string[] },
): Promise<{ migrated_saved_count: number; total_saved_count: number }> {
  const { data } = await apiClient.post<{ migrated_saved_count: number; total_saved_count: number }>(
    "/api/auth/migrate-local",
    payload,
    { headers: authHeaders(token) },
  );
  return data;
}

export async function unsubscribeWithToken(
  token: string,
  scope: "marketing" | "recommendations" | "saved_searches" | "ai_summaries" = "marketing",
): Promise<UnsubscribeResponse> {
  const { data } = await apiClient.post<UnsubscribeResponse>("/api/auth/unsubscribe", {
    token,
    scope,
  });
  return data;
}

export async function sendRecommendationsEmail(
  token: string,
  payload: { listing_purpose?: "buy" | "rent"; top_k?: number } = {},
): Promise<EmailDeliveryResponse> {
  const { data } = await apiClient.post<EmailDeliveryResponse>("/api/emails/recommendations", payload, {
    headers: authHeaders(token),
  });
  return data;
}

export async function sendSavedSearchEmail(
  token: string,
  payload: { query: string; listing_purpose?: "buy" | "rent"; top_k?: number },
): Promise<EmailDeliveryResponse> {
  const { data } = await apiClient.post<EmailDeliveryResponse>("/api/emails/saved-search", payload, {
    headers: authHeaders(token),
  });
  return data;
}

export async function sendPropertySummaryEmail(
  token: string,
  payload: { property_id: string; notes?: string },
): Promise<EmailDeliveryResponse> {
  const { data } = await apiClient.post<EmailDeliveryResponse>("/api/emails/property-summary", payload, {
    headers: authHeaders(token),
  });
  return data;
}

export async function sendConversationSummaryEmail(
  token: string,
  payload: {
    title: string;
    turns: Array<{ role: "user" | "assistant"; content: string }>;
    recommended_property_ids?: string[];
  },
): Promise<EmailDeliveryResponse> {
  const { data } = await apiClient.post<EmailDeliveryResponse>("/api/emails/conversation-summary", payload, {
    headers: authHeaders(token),
  });
  return data;
}

export async function fetchCustomerEmailLogs(token: string): Promise<EmailDeliveryResponse[]> {
  const { data } = await apiClient.get<EmailDeliveryResponse[]>("/api/emails/logs", {
    headers: authHeaders(token),
  });
  return data;
}
