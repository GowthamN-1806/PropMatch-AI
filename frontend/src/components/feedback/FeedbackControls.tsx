import { useState } from "react";
import {
  Bookmark,
  Check,
  GitCompare,
  MessageSquareText,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useSession } from "../../context/SessionContext";
import { useFeedbackActions } from "../../hooks/useFeedbackActions";
import type { FeedbackSignal } from "../../types/feedback";
import type { ListingPurpose } from "../../types/property";
import { cn } from "../../utils/cn";

interface FeedbackControlsProps {
  propertyId: string;
  listingPurpose?: ListingPurpose;
  compact?: boolean;
  showCompare?: boolean;
  showAskAi?: boolean;
}

export function FeedbackControls({
  propertyId,
  listingPurpose,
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
  const [saveNotice, setSaveNotice] = useState<string | null>(null);

  const state = feedbackByProperty[propertyId];
  const isLiked = state?.reaction === "like";
  const isDisliked = state?.reaction === "dislike";
  const isSaved = state?.bookmark === "save";
  const isCompared = comparisonIds.includes(propertyId);
  const busyHere = isSubmitting && pendingPropertyId === propertyId;

  const handleFeedback = async (signal: FeedbackSignal) => {
    setSaveNotice(null);
    try {
      await sendFeedback(propertyId, signal);
      if (signal === "save") {
        setSaveNotice("Saved to your shortlist.");
      } else if (signal === "unsave") {
        setSaveNotice("Removed from saved properties.");
      }
    } catch {
      // Error surfaced cleanly via errorMessage below.
    }
  };

  const handleToggleCompare = () => {
    const res = toggleComparisonId(propertyId, listingPurpose);
    if (res.purposeMismatch) {
      setCompareNotice(
        "Cannot mix Buy and Rent properties in a comparison. Clear current comparison first.",
      );
    } else if (res.limitReached) {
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
          aria-label="Like"
          title={isLiked ? "Liked" : "Like property"}
          className={cn(
            "inline-flex items-center justify-center gap-1.5 rounded-xl border transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60",
            compact ? "h-10 w-10 p-0" : "px-3.5 py-2 text-sm font-medium",
            isLiked
              ? "border-forest-700 bg-forest-800 text-white"
              : "border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] hover:border-forest-700/50 hover:text-forest-700 dark:hover:text-emerald-400",
          )}
        >
          <ThumbsUp className="h-4 w-4" />
          {!compact && (busyHere && pendingSignal === "like" ? "Saving..." : isLiked ? "Liked" : "Like")}
        </button>

        <button
          type="button"
          onClick={() => void handleFeedback("dislike")}
          disabled={busyHere}
          aria-pressed={isDisliked}
          aria-label="Dislike"
          title={isDisliked ? "Disliked" : "Dislike property"}
          className={cn(
            "inline-flex items-center justify-center gap-1.5 rounded-xl border transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60",
            compact ? "h-10 w-10 p-0" : "px-3.5 py-2 text-sm font-medium",
            isDisliked
              ? "border-rose-700 bg-rose-700 text-white"
              : "border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] hover:border-rose-400 hover:text-rose-600 dark:hover:text-rose-400",
          )}
        >
          <ThumbsDown className="h-4 w-4" />
          {!compact &&
            (busyHere && pendingSignal === "dislike"
              ? "Saving..."
              : isDisliked
                ? "Disliked"
                : "Dislike")}
        </button>

        <button
          type="button"
          onClick={() => void handleFeedback(isSaved ? "unsave" : "save")}
          disabled={busyHere}
          aria-pressed={isSaved}
          aria-label="Save"
          title={isSaved ? "Saved to shortlist" : "Save property"}
          className={cn(
            "inline-flex items-center justify-center gap-1.5 rounded-xl border transition-colors duration-150 disabled:cursor-not-allowed disabled:opacity-60",
            compact ? "h-10 w-10 p-0" : "px-3.5 py-2 text-sm font-medium",
            isSaved
              ? "border-gold-500 bg-gold-500/15 text-[var(--color-text-title)]"
              : "border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] hover:border-gold-500/60 hover:text-[var(--color-text-title)]",
          )}
        >
          <Bookmark className={cn("h-4 w-4", isSaved && "fill-current text-gold-500")} />
          {!compact &&
            (busyHere && (pendingSignal === "save" || pendingSignal === "unsave")
              ? "Updating..."
              : isSaved
                ? "Saved"
                : "Save")}
        </button>

        {showCompare && (
          <button
            type="button"
            onClick={handleToggleCompare}
            aria-pressed={isCompared}
            aria-label="Compare"
            title={isCompared ? "In comparison" : "Add to comparison"}
            className={cn(
              "inline-flex items-center justify-center gap-1.5 rounded-xl border transition-colors duration-150",
              compact ? "h-10 w-10 p-0" : "px-3.5 py-2 text-sm font-medium",
              isCompared
                ? "border-forest-800 bg-forest-800 text-white"
                : "border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] hover:border-forest-700/60 hover:text-[var(--color-text-title)]",
            )}
          >
            {isCompared ? (
              <Check className="h-4 w-4 text-gold-400" />
            ) : (
              <GitCompare className="h-4 w-4" />
            )}
            {!compact &&
              (isCompared ? `In Compare (${comparisonIds.length}/4)` : "Compare")}
          </button>
        )}

        {showAskAi && !compact && (
          <button
            type="button"
            onClick={handleAskAi}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3.5 py-2 text-sm font-medium text-[var(--color-text-body)] transition-colors duration-150 hover:border-forest-700/60 hover:text-forest-700 dark:hover:text-gold-400"
          >
            <MessageSquareText className="h-4 w-4" />
            Ask AI
          </button>
        )}
      </div>

      {compareNotice && (
        <p role="status" className="text-xs font-medium text-amber-700 dark:text-amber-300">
          {compareNotice}
        </p>
      )}
      {saveNotice && (
        <p role="status" className="text-xs font-medium text-forest-700 dark:text-emerald-400">
          {saveNotice}
        </p>
      )}
      {errorMessage && (
        <p role="alert" className="text-xs text-rose-600 dark:text-rose-400">
          {errorMessage}
        </p>
      )}
    </div>
  );
}
