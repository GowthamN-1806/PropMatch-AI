import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { submitFeedback } from "../services/feedbackService";
import type { FeedbackResponse, FeedbackSignal } from "../types/feedback";

export function useFeedbackActions() {
  const queryClient = useQueryClient();
  const {
    ensureUserId,
    refreshUserId,
    latestSearch,
    applyConfirmedFeedback,
  } = useSession();

  const mutation = useMutation<
    FeedbackResponse,
    unknown,
    { propertyId: string; signal: FeedbackSignal }
  >({
    mutationFn: async ({ propertyId, signal }) => {
      const currentUserId = await ensureUserId();
      try {
        return await submitFeedback({
          user_id: currentUserId,
          property_id: propertyId,
          search_id: latestSearch?.search_id ?? null,
          signal,
        });
      } catch (err) {
        // If localStorage held an old UUID from a prior DB, register a fresh backend user once.
        if (err instanceof AxiosError && err.response?.status === 404) {
          const apiErr = err.response.data as { error?: { code?: string } } | undefined;
          if (apiErr?.error?.code === "USER_NOT_FOUND") {
            const newUserId = await refreshUserId();
            return submitFeedback({
              user_id: newUserId,
              property_id: propertyId,
              search_id: latestSearch?.search_id ?? null,
              signal,
            });
          }
        }
        throw err;
      }
    },
    onSuccess: (confirmed) => {
      applyConfirmedFeedback(confirmed);
      void queryClient.invalidateQueries({
        queryKey: ["personalized-recommendations"],
      });
    },
  });

  return {
    sendFeedback: (propertyId: string, signal: FeedbackSignal) =>
      mutation.mutateAsync({ propertyId, signal }),
    isSubmitting: mutation.isPending,
    pendingPropertyId: mutation.variables?.propertyId ?? null,
    pendingSignal: mutation.variables?.signal ?? null,
    errorMessage: mutation.isError
      ? extractApiErrorMessage(mutation.error)
      : null,
    resetError: mutation.reset,
  };
}
