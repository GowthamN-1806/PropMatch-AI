import { apiClient } from "./apiClient";
import type {
  AnonymousUserResponse,
  FeedbackRequest,
  FeedbackResponse,
} from "../types/feedback";

export async function createAnonymousUser(): Promise<AnonymousUserResponse> {
  const response = await apiClient.post<AnonymousUserResponse>(
    "/api/users/anonymous",
  );
  return response.data;
}

export async function submitFeedback(
  payload: FeedbackRequest,
): Promise<FeedbackResponse> {
  const response = await apiClient.post<FeedbackResponse>(
    "/api/feedback",
    payload,
  );
  return response.data;
}
