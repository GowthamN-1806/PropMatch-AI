import { AlertTriangle, SlidersHorizontal } from "lucide-react";
import type { HybridSearchResponse } from "../../types/search";
import { formatAed, formatBedrooms, formatMetroDistance } from "../../utils/formatters";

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
    active_weights,
    total_results,
    latency_ms,
    warnings,
    threshold_metadata,
  } = searchResponse;

  const chips: string[] = [];
  if (preferences.communities.length > 0) {
    chips.push(`Communities: ${preferences.communities.join(", ")}`);
  }
  if (preferences.property_type) {
    chips.push(`Type: ${preferences.property_type}`);
  }
  if (preferences.bedrooms !== null) {
    chips.push(`Layout: ${formatBedrooms(preferences.bedrooms)}`);
  }
  if (preferences.budget_min !== null) {
    chips.push(`Min: ${formatAed(preferences.budget_min)}`);
  }
  if (preferences.budget_max !== null) {
    chips.push(`Max: ${formatAed(preferences.budget_max)}`);
  }
  if (preferences.max_metro_distance_m !== null) {
    chips.push(`Metro <= ${formatMetroDistance(preferences.max_metro_distance_m)}`);
  }
  if (preferences.preferred_noise_level) {
    chips.push(`Noise: ${preferences.preferred_noise_level}`);
  }
  if (preferences.preferred_yield !== null) {
    chips.push(`Target Yield: ${preferences.preferred_yield}%`);
  }

  return (
    <section className="space-y-3 rounded-2xl border border-navy-800 bg-navy-900/75 p-5 text-sm text-warm-50">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-4 w-4 text-gold-400" />
          <span className="font-semibold text-warm-50">
            {total_results} Ranked {total_results === 1 ? "Match" : "Matches"}
          </span>
          <span className="font-mono text-xs text-warm-200/60">
            · {(latency_ms / 1000).toFixed(2)}s
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-full border border-teal-500/30 bg-teal-600/15 px-2.5 py-0.5 font-medium text-teal-400">
            Parser: {extraction_source === "gemini" ? "Gemini Structured" : "Deterministic Fallback"}
          </span>
          {Object.entries(active_weights).map(([comp, weight]) => (
            <span
              key={comp}
              className="rounded-md border border-navy-700 bg-navy-950 px-2 py-0.5 font-mono text-[11px] text-warm-200/80"
            >
              {comp}: {Math.round(weight * 100)}%
            </span>
          ))}
        </div>
      </div>

      {chips.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {chips.map((chip) => (
            <span
              key={chip}
              className="rounded-lg border border-navy-700 bg-navy-950/70 px-2.5 py-1 text-xs text-warm-100"
            >
              {chip}
            </span>
          ))}
        </div>
      )}

      {relaxed_filters.length > 0 && (
        <div className="flex items-start gap-2.5 rounded-xl border border-gold-500/30 bg-gold-500/10 px-4 py-3 text-xs text-gold-400">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-gold-500" />
          <div>
            <p className="font-semibold text-warm-50">
              Transparent Constraint Relaxation Applied
            </p>
            <p className="mt-0.5 text-warm-200/85">
              Fewer than 3 properties matched strict filters, so non-ceiling constraints were relaxed:{" "}
              {relaxed_filters.map((item) => item.constraint).join(", ")}. Explicit maximum budgets are never relaxed.
            </p>
          </div>
        </div>
      )}

      {threshold_metadata.threshold_enabled && threshold_metadata.filtered_out_count > 0 && (
        <p className="text-xs text-warm-200/70">
          Minimum score threshold ({threshold_metadata.min_score}) removed{" "}
          {threshold_metadata.filtered_out_count} low-scoring candidate(s).
        </p>
      )}

      {warnings.length > 0 && (
        <p className="text-xs text-warm-200/65">
          Note: {warnings.join(" ")}
        </p>
      )}
    </section>
  );
}
