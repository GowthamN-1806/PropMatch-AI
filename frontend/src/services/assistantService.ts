import { apiClient } from "./apiClient";
import type {
  AssistantChatRequest,
  AssistantChatResponse,
  ChunkSourceResponse,
} from "../types/assistant";

export async function sendAssistantMessage(
  payload: AssistantChatRequest,
): Promise<AssistantChatResponse> {
  const response = await apiClient.post<AssistantChatResponse>(
    "/api/assistant/chat",
    payload,
  );
  return response.data;
}

export async function getChunkSource(
  chunkId: string,
  sessionId?: string | null,
): Promise<ChunkSourceResponse> {
  const response = await apiClient.get<ChunkSourceResponse>(
    `/api/assistant/sources/${encodeURIComponent(chunkId)}`,
    {
      params: sessionId ? { session_id: sessionId } : undefined,
    },
  );
  return response.data;
}
