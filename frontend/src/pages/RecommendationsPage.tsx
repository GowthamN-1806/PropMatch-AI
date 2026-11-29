import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { Bookmark, Building, Info, KeyRound, SlidersHorizontal, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { CatalogPropertyCard } from "../components/properties/CatalogPropertyCard";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { getPersonalizedRecommendations } from "../services/recommendationService";
import type { ListingPurpose } from "../types/property";
import { cn } from "../utils/cn";
import {
  formatAed,
  formatAnnualRent,
  formatBedrooms,
  formatMonthlyRent,
} from "../utils/formatters";

export function RecommendationsPage() {
  const {
    userId,
    isInitializingUser,
    refreshUserId,
    latestSearch,
    savedPropertyIds,
  } = useSession();
  const [purposeFilter, setPurposeFilter] = useState<"all" | ListingPurpose>("all");

  const queryPurpose = purposeFilter === "all" ? undefined : purposeFilter;

  const recsQuery = useQuery({
    queryKey: ["personalized-recommendations", userId, purposeFilter],
    queryFn: async () => {
      try {
        return await getPersonalizedRecommendations(userId!, 12, queryPurpose);
      } catch (err) {
        if (err instanceof AxiosError && err.response?.status === 404) {
          const newId = await refreshUserId();
          return getPersonalizedRecommendations(newId, 12, queryPurpose);
        }
        throw err;
      }
    },
    enabled: Boolean(userId),
  });

  const data = recsQuery.data;

  const filteredRecommendations = (data?.recommendations ?? []).filter((rec) => {
    if (purposeFilter === "all") return true;
    return (rec.property.listing_purpose ?? "buy") === purposeFilter;
  });

  // Extract active preference summary from latest search (without fabricating any values)
  const prefs = latestSearch?.preferences;
  const preferenceChips: string[] = [];
  if (prefs) {
    if (prefs.listing_purpose) {
      preferenceChips.push(`Purpose: ${prefs.listing_purpose === "rent" ? "Rent" : "Buy"}`);
    }
    if (prefs.communities.length > 0) {
      preferenceChips.push(`Communities: ${prefs.communities.join(", ")}`);
    }
    if (prefs.property_type) {
      preferenceChips.push(`Type: ${prefs.property_type}`);
    }
    if (prefs.bedrooms !== null) {
      preferenceChips.push(`Bedrooms: ${formatBedrooms(prefs.bedrooms)}`);
    }
    if (prefs.monthly_budget_max != null) {
      preferenceChips.push(`Max Rent: ${formatMonthlyRent(prefs.monthly_budget_max)}`);
    } else if (prefs.annual_budget_max != null) {
      preferenceChips.push(`Max Rent: ${formatAnnualRent(prefs.annual_budget_max)}`);
    } else if (prefs.budget_max != null) {
      preferenceChips.push(`Max Budget: ${formatAed(prefs.budget_max)}`);
    }
  }

  return (
    <div className="space-y-8">
      {/* Header Banner */}
      <section className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8 lg:p-10">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3.5 py-1 text-sm font-medium text-gold-600 dark:text-gold-400">
              <Sparkles className="h-4 w-4 text-gold-500" />
              Curated For You
            </div>
            <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-[48px] sm:leading-[1.12]">
              My Recommendations
            </h1>
            <p className="text-[17px] leading-relaxed text-[var(--color-text-body)]">
              Tailored home suggestions shaped by your likes, saved properties,
              and recent searches across Dubai&apos;s Buy and Rent collections.
            </p>
          </div>

          {data && (
            <div className="flex flex-wrap gap-2.5 text-sm">
              <span className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[var(--color-text-title)]">
                Liked: <strong className="text-forest-700 dark:text-emerald-400">{data.liked_count}</strong>
              </span>
              <span className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[var(--color-text-title)]">
                Disliked: <strong className="text-rose-600 dark:text-rose-400">{data.disliked_count}</strong>
              </span>
              <Link
                to="/saved"
                className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[var(--color-text-title)] transition-colors hover:border-gold-500/60"
              >
                <Bookmark className="h-4 w-4 text-gold-500" />
                Saved:{" "}
                <strong className="text-gold-600 dark:text-gold-400">
                  {Math.max(data.saved_count, savedPropertyIds.length)}
                </strong>
              </Link>
            </div>
          )}
        </div>

        {data && (
          <div className="mt-6 flex items-start gap-3 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70 px-5 py-4 text-[15px] text-[var(--color-text-body)]">
            <Info className="mt-0.5 h-5 w-5 shrink-0 text-gold-500" />
            <div>
              {data.is_cold_start ? (
                <span>
                  <strong>Cold-Start Mode:</strong> You haven&apos;t liked or disliked a property yet. Showing top Dubai highlights until you share your preferences.
                </span>
              ) : (
                <span>
                  <strong>Personalized Matches Active:</strong> Ranked to match the homes and neighborhoods you liked.
                  {data.excluded_disliked_ids.length > 0 && (
                    <>
                      {" "}
                      Disliked properties are automatically excluded.
                    </>
                  )}
                </span>
              )}
            </div>
          </div>
        )}

        {/* Active Search Preferences Summary */}
        {preferenceChips.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-2 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/50 px-4 py-2.5 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--color-text-subtle)] uppercase">
              <SlidersHorizontal className="h-3.5 w-3.5 text-forest-700 dark:text-gold-400" />
              Recent Search Context:
            </span>
            {preferenceChips.map((chip) => (
              <span
                key={chip}
                className="rounded-md border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-2.5 py-0.5 text-[11px] text-[var(--color-text-title)]"
              >
                {chip}
              </span>
            ))}
          </div>
        )}

        {/* Purpose Filter Pills */}
        <div className="mt-6 flex items-center gap-2 border-t border-[var(--color-border-card)] pt-4">
          <span className="text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
            Filter Portfolio:
          </span>
          <div className="flex rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] p-1">
            <button
              type="button"
              onClick={() => setPurposeFilter("all")}
              className={cn(
                "rounded-md px-3 py-1 text-xs font-semibold transition-all",
                purposeFilter === "all"
                  ? "bg-forest-800 text-white shadow-xs"
                  : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
              )}
            >
              All Listings
            </button>
            <button
              type="button"
              onClick={() => setPurposeFilter("buy")}
              className={cn(
                "inline-flex items-center gap-1 rounded-md px-3 py-1 text-xs font-semibold transition-all",
                purposeFilter === "buy"
                  ? "bg-terracotta-500 text-white shadow-xs"
                  : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
              )}
            >
              <Building className="h-3 w-3" />
              For Sale
            </button>
            <button
              type="button"
              onClick={() => setPurposeFilter("rent")}
              className={cn(
                "inline-flex items-center gap-1 rounded-md px-3 py-1 text-xs font-semibold transition-all",
                purposeFilter === "rent"
                  ? "bg-forest-800 text-white shadow-xs"
                  : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
              )}
            >
              <KeyRound className="h-3 w-3" />
              For Rent
            </button>
          </div>
        </div>
      </section>

      {/* Recommendations Grid */}
      {recsQuery.isError && (
        <ErrorAlert
          title="Could not load personalized recommendations"
          message={extractApiErrorMessage(recsQuery.error)}
          onRetry={() => void recsQuery.refetch()}
        />
      )}

      {recsQuery.isLoading || isInitializingUser ? (
        <LoadingSkeleton count={4} />
      ) : filteredRecommendations.length === 0 ? (
        <EmptyState
          title="No Recommendations In Selected Category"
          description="Explore properties on the Discover page and like or save items to cultivate your tailored recommendations."
        />
      ) : (
        <div className="grid w-full gap-5 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {filteredRecommendations.map((item) => (
            <CatalogPropertyCard
              key={item.property.id}
              property={item.property}
              badgeText={`${Math.round(item.match_percentage)}% Fit`}
              explanation={item.explanation}
            />
          ))}
        </div>
      )}
    </div>
  );
}
