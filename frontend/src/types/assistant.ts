import type { Property } from "./property";

export interface CitationItem {
  source_label: string;
  chunk_id: string;
  source_type: string;
  title: string;
  property_id: string | null;
  community: string | null;
  cosine_similarity: number;
}

export interface GroundingMetadata {
  guard_status: "passed" | "repaired_with_fallback" | "abstained";
  citation_validation: "valid" | "failed";
  fallback_used: boolean;
  abstained: boolean;
  rejected_statements_count: number;
  rejection_reasons: string[];
}

export interface AssistantChatRequest {
  session_id: string;
  message: string;
  active_search_id?: string | null;
  active_property_ids?: string[];
}

export interface AssistantChatResponse {
  session_id: string;
  turn_id: string;
  intent: string;
  answer: string;
  citations: CitationItem[];
  referenced_property_ids: string[];
  property_cards: Property[];
  follow_up_suggestions: string[];
  grounding_metadata: GroundingMetadata;
  active_search_id: string | null;
  extra_data: Record<string, unknown>;
}

export interface ChunkSourceResponse {
  chunk_id: string;
  source_type: string;
  source_id: string;
  title: string;
  content: string;
  property_id: string | null;
  community: string | null;
  token_estimate: number;
  dataset_version: string;
}
