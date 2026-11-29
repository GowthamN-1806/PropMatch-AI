export interface PropertyPreferences {
  preferred_listing_purpose: "buy" | "rent";
  preferred_communities: string[];
  budget_min: number | null;
  budget_max: number | null;
  preferred_property_types: string[];
  preferred_bedrooms: number | null;
}

export interface EmailPreferences {
  pref_essential_account: boolean;
  pref_personalized_recommendations: boolean;
  pref_saved_search_updates: boolean;
  pref_ai_summaries: boolean;
  unsubscribed_all_marketing: boolean;
}

export interface CustomerProfile {
  id: string;
  auth_user_id: string;
  linked_user_id: string;
  email: string;
  display_name: string | null;
  email_verified: boolean;
  welcome_email_sent: boolean;
  property_preferences: PropertyPreferences;
  email_preferences: EmailPreferences;
  created_at: string;
  last_sign_in_at: string | null;
}

export interface MagicLinkResponse {
  status: "sent" | "dry_run" | "rate_limited";
  message: string;
  auth_provider: "supabase" | "local_magic_link";
  email: string;
  expires_in_seconds: number;
  delivery_status: string;
  dev_magic_link?: string | null;
}

export interface AuthSessionResponse {
  session_token: string;
  token_type: "bearer";
  expires_at: string;
  is_new_account: boolean;
  welcome_email_status?: string | null;
  migrated_saved_count: number;
  customer: CustomerProfile;
}

export interface UpdateCustomerPreferencesPayload {
  display_name?: string | null;
  preferred_listing_purpose?: "buy" | "rent";
  preferred_communities?: string[];
  budget_min?: number | null;
  budget_max?: number | null;
  preferred_property_types?: string[];
  preferred_bedrooms?: number | null;
  pref_personalized_recommendations?: boolean;
  pref_saved_search_updates?: boolean;
  pref_ai_summaries?: boolean;
  unsubscribed_all_marketing?: boolean;
}

export interface EmailDeliveryResponse {
  email_log_id: string;
  email_type: string;
  recipient_email: string;
  status: "sent" | "dry_run" | "failed" | "suppressed";
  provider: string;
  provider_message_id?: string | null;
  message: string;
  created_at: string;
}

export interface UnsubscribeResponse {
  status: "unsubscribed";
  email: string;
  scope: string;
  message: string;
}
