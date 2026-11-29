import { AlertTriangle, SlidersHorizontal } from "lucide-react";
import type { HybridSearchResponse } from "../../types/search";
import {
  formatAed,
  formatAnnualRent,
  formatBedrooms,
  formatFurnishing,
  formatLeaseDuration,
  formatMetroDistance,
  formatMonthlyRent,
  formatPaymentFrequency,
} from "../../utils/formatters";

interface ExtractionSummaryBarProps {
  searchResponse: HybridSearchResponse;
}

export function ExtractionSummaryBar({
  searchResponse,
}: ExtractionSummaryBarProps) {
  const {
    preferences,
    extraction_source,
    relaxed_filters,
    total_results,
    latency_ms,
    warnings,
    threshold_metadata,
    listing_purpose,
  } = searchResponse;

  const isRent =
    listing_purpose === "rent" || preferences.listing_purpose === "rent";

  const chips: string[] = [];

  // Purpose badge chip
  chips.push(isRent ? "Rent" : "Buy");

  if (preferences.communities.length > 0) {
    chips.push(preferences.communities.join(", "));
  }
  if (preferences.property_type) {
    chips.push(preferences.property_type);
  }
  if (preferences.bedrooms !== null) {
    const bedroomLabel = formatBedrooms(preferences.bedrooms);
    if (!chips.includes(bedroomLabel)) {
      chips.push(bedroomLabel);
    }
  }

  // Purpose-specific budget chips
  if (isRent) {
    if (preferences.monthly_budget_max != null) {
      chips.push(`Max ${formatMonthlyRent(preferences.monthly_budget_max)}`);
    } else if (preferences.annual_budget_max != null) {
      chips.push(`Max ${formatAnnualRent(preferences.annual_budget_max)}`);
    } else if (preferences.budget_max != null) {
      chips.push(`Max ${formatAed(preferences.budget_max)}`);
    }

    if (preferences.lease_duration_type) {
      chips.push(formatLeaseDuration(preferences.lease_duration_type));
    }
    if (preferences.furnishing_status) {
      chips.push(formatFurnishing(preferences.furnishing_status));
    }
    if (preferences.payment_frequency) {
      chips.push(formatPaymentFrequency(preferences.payment_frequency));
    }
  } else {
    if (preferences.budget_min !== null) {
      chips.push(`Min ${formatAed(preferences.budget_min)}`);
    }
    if (preferences.budget_max !== null) {
      chips.push(`Max ${formatAed(preferences.budget_max)}`);
    }
    if (preferences.preferred_yield !== null) {
      chips.push(`Yield >= ${preferences.preferred_yield}%`);
    }
  }

  if (preferences.max_metro_distance_m !== null) {
    chips.push(`Metro <= ${formatMetroDistance(preferences.max_metro_distance_m)}`);
  }
  if (preferences.preferred_noise_level) {
    chips.push(`${preferences.preferred_noise_level} noise`);
  }

  return (
    <section className="space-y-3 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-3.5 text-sm text-[var(--color-text-body)] shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-forest-700 dark:text-gold-400" />
          <span className="font-semibold text-[var(--color-text-title)]">
            {total_results} {total_results === 1 ? "Match" : "Matches"}
          </span>
          <span className="font-mono text-xs text-[var(--color-text-subtle)]">
            · {(latency_ms / 1000).toFixed(2)}s
          </span>
          {chips.map((chip, idx) => (
            <span
              key={`${chip}-${idx}`}
              className="rounded-md border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-2.5 py-0.5 text-xs text-[var(--color-text-title)]"
            >
              {chip}
            </span>
          ))}
        </div>

        <span className="rounded-full border border-forest-600/30 bg-forest-800/10 px-2.5 py-0.5 text-xs font-medium text-forest-800 dark:border-forest-500/40 dark:bg-forest-900/60 dark:text-forest-300">
          {extraction_source === "gemini" ? "Gemini AI Extracted" : "Rule Extracted"}
        </span>
      </div>

      {relaxed_filters.length > 0 && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-lg border border-gold-500/30 bg-gold-500/10 px-3 py-2 text-xs text-[var(--color-text-title)]"
        >
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-600 dark:text-gold-400" />
          <span>
            <strong className="font-medium text-gold-700 dark:text-gold-300">
              Constraints relaxed:
            </strong>{" "}
            {relaxed_filters.map((item) => item.constraint).join(", ")} were broadened to find matches while keeping your maximum budget fixed.
          </span>
        </div>
      )}

      {threshold_metadata.threshold_enabled &&
        threshold_metadata.filtered_out_count > 0 && (
          <p className="text-xs text-[var(--color-text-subtle)]">
            Minimum score threshold ({threshold_metadata.min_score}) removed{" "}
            {threshold_metadata.filtered_out_count} low-scoring candidate(s).
          </p>
        )}

      {warnings.length > 0 && (
        <p className="text-xs text-[var(--color-text-subtle)]">
          {warnings.join(" · ")}
        </p>
      )}
    </section>
  );
}
