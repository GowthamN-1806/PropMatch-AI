import { useState } from "react";
import { Bookmark, Check, GitCompare, MessageSquareText, ThumbsDown, ThumbsUp } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useSession } from "../../context/SessionContext";
import { useFeedbackActions } from "../../hooks/useFeedbackActions";
import type { FeedbackSignal } from "../../types/feedback";
import { cn } from "../../utils/cn";

interface FeedbackControlsProps {
  propertyId: string;
  compact?: boolean;
  showCompare?: boolean;
  showAskAi?: boolean;
}

export function FeedbackControls({
  propertyId,
  compact = false,
  showCompare = true,
  showAskAi = true,
}: FeedbackControlsProps) {
  const navigate = useNavigate();
  const {
    feedbackByProperty,
    comparisonIds,
    toggleComparisonId,
  } = useSession();
  const {
    sendFeedback,
    isSubmitting,
    pendingPropertyId,
    pendingSignal,
    errorMessage,
  } = useFeedbackActions();
  const [compareNotice, setCompareNotice] = useState<string | null>(null);

  const state = feedbackByProperty[propertyId];
  const isLiked = state?.reaction === "like";
  const isDisliked = state?.reaction === "dislike";
  const isSaved = state?.bookmark === "save";
  const isCompared = comparisonIds.includes(propertyId);
  const busyHere = isSubmitting && pendingPropertyId === propertyId;

  const handleFeedback = async (signal: FeedbackSignal) => {
    try {
      await sendFeedback(propertyId, signal);
    } catch {
      // Error surfaced cleanly via errorMessage below.
    }
  };

  const handleToggleCompare = () => {
    const res = toggleComparisonId(propertyId);
    if (res.limitReached) {
      setCompareNotice("Maximum 4 properties can be compared at once.");
    } else {
      setCompareNotice(null);
    }
  };

  const handleAskAi = () => {
    navigate(`/assistant?propertyId=${encodeURIComponent(propertyId)}`);
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => void handleFeedback("like")}
          disabled={busyHere}
          aria-pressed={isLiked}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60",
            isLiked
              ? "border-teal-600 bg-teal-600 text-white"
              : "border-warm-200 bg-white text-ink-700 hover:border-teal-600/50 hover:text-teal-700",
          )}
        >
          <ThumbsUp className="h-3.5 w-3.5" />
          {busyHere && pendingSignal === "like" ? "Saving..." : isLiked ? "Liked" : "Like"}
        </button>

        <button
          type="button"
          onClick={() => void handleFeedback("dislike")}
          disabled={busyHere}
          aria-pressed={isDisliked}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60",
            isDisliked
              ? "border-rose-700 bg-rose-700 text-white"
              : "border-warm-200 bg-white text-ink-700 hover:border-rose-400 hover:text-rose-700",
          )}
        >
          <ThumbsDown className="h-3.5 w-3.5" />
          {busyHere && pendingSignal === "dislike"
            ? "Saving..."
            : isDisliked
              ? "Disliked"
              : "Dislike"}
        </button>

        <button
          type="button"
          onClick={() => void handleFeedback(isSaved ? "unsave" : "save")}
          disabled={busyHere}
          aria-pressed={isSaved}
          className={cn(
            "inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60",
            isSaved
              ? "border-gold-500 bg-gold-500/15 text-ink-900"
              : "border-warm-200 bg-white text-ink-700 hover:border-gold-500/60 hover:text-ink-900",
          )}
        >
          <Bookmark className={cn("h-3.5 w-3.5", isSaved && "fill-current text-gold-500")} />
          {busyHere && (pendingSignal === "save" || pendingSignal === "unsave")
            ? "Updating..."
            : isSaved
              ? "Saved"
              : "Save"}
        </button>

        {showCompare && (
          <button
            type="button"
            onClick={handleToggleCompare}
            aria-pressed={isCompared}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-150",
              isCompared
                ? "border-navy-900 bg-navy-900 text-warm-50"
                : "border-warm-200 bg-white text-ink-700 hover:border-navy-700 hover:text-navy-900",
            )}
          >
            {isCompared ? (
              <Check className="h-3.5 w-3.5 text-gold-400" />
            ) : (
              <GitCompare className="h-3.5 w-3.5" />
            )}
            {isCompared
              ? compact
                ? "Comparing"
                : `In Compare (${comparisonIds.length}/4)`
              : "Compare"}
          </button>
        )}

        {showAskAi && (
          <button
            type="button"
            onClick={handleAskAi}
            className="inline-flex items-center gap-1.5 rounded-lg border border-teal-600/35 bg-teal-600/10 px-3 py-1.5 text-xs font-medium text-teal-700 transition-colors duration-150 hover:bg-teal-600/20"
          >
            <MessageSquareText className="h-3.5 w-3.5" />
            Ask AI
          </button>
        )}
      </div>

      {compareNotice && (
        <p className="text-xs text-amber-700">{compareNotice}</p>
      )}
      {errorMessage && pendingPropertyId === propertyId && (
        <p role="alert" className="text-xs text-rose-700">
          Feedback failed: {errorMessage}
        </p>
      )}
    </div>
  );
}
