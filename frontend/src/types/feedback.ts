export type FeedbackSignal = "like" | "dislike" | "save" | "unsave";

export interface AnonymousUserResponse {
  user_id: string;
  created_at: string;
  last_active_at: string;
}

export interface FeedbackRequest {
  user_id: string;
  property_id: string;
  search_id?: string | null;
  signal: FeedbackSignal;
}

export interface FeedbackResponse {
  id: string;
  user_id: string;
  property_id: string;
  search_id: string | null;
  signal: FeedbackSignal;
  signal_category: "reaction" | "bookmark";
  reaction_state: "like" | "dislike" | null;
  bookmark_state: "save" | "unsave" | null;
  preference_vector_updated: boolean;
  updated_at: string;
}

export interface PropertyFeedbackState {
  reaction: "like" | "dislike" | null;
  bookmark: "save" | "unsave" | null;
}
