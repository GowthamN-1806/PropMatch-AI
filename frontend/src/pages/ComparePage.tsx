import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Building, GitCompare, KeyRound, Plus, Trash2, X } from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { ComparisonMatrix } from "../components/comparison/ComparisonMatrix";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { compareProperties } from "../services/comparisonService";
import { fetchAllPortfolioProperties } from "../services/propertyService";
import type { ListingPurpose } from "../types/property";
import { cn } from "../utils/cn";
import { formatPropertyPriceOrRent } from "../utils/formatters";

export function ComparePage() {
  const {
    comparisonIds,
    comparisonPurpose,
    toggleComparisonId,
    setComparisonIds,
    clearComparison,
    latestSearch,
    activePurpose,
  } = useSession();
  const [selectedAddId, setSelectedAddId] = useState<string>("");
  const [compareNotice, setCompareNotice] = useState<string | null>(null);
  const [browsePurpose, setBrowsePurpose] = useState<ListingPurpose>(
    comparisonPurpose ?? activePurpose,
  );

  const effectivePurpose: ListingPurpose =
    comparisonIds.length > 0 && comparisonPurpose
      ? comparisonPurpose
      : browsePurpose;

  const allPropertiesQuery = useQuery({
    queryKey: ["all-portfolio-properties"],
    queryFn: () => fetchAllPortfolioProperties(),
  });

  const canCompare = comparisonIds.length >= 2 && comparisonIds.length <= 4;

  const compareQuery = useQuery({
    queryKey: ["property-compare", comparisonIds, latestSearch?.search_id],
    queryFn: () =>
      compareProperties({
        property_ids: comparisonIds,
        search_id: latestSearch?.search_id ?? null,
      }),
    enabled: canCompare,
  });

  const availableOptions = useMemo(() => {
    return (allPropertiesQuery.data ?? []).filter(
      (prop) =>
        !comparisonIds.includes(prop.id) &&
        (prop.listing_purpose ?? "buy") === effectivePurpose,
    );
  }, [allPropertiesQuery.data, comparisonIds, effectivePurpose]);

  const handleAddProperty = () => {
    if (!selectedAddId || comparisonIds.length >= 4) {
      return;
    }
    const targetProp = (allPropertiesQuery.data ?? []).find(
      (p) => p.id === selectedAddId,
    );
    const res = toggleComparisonId(selectedAddId, targetProp?.listing_purpose);
    if (res.purposeMismatch) {
      setCompareNotice(
        "Cannot mix Buy and Rent properties in a comparison. Clear current comparison first.",
      );
      return;
    }
    if (res.limitReached) {
      setCompareNotice("Maximum 4 properties can be compared at once.");
      return;
    }
    setCompareNotice(null);
    setSelectedAddId("");
  };

  const handleRemoveProperty = (idToRemove: string) => {
    const next = comparisonIds.filter((id) => id !== idToRemove);
    setComparisonIds(next, next.length > 0 ? effectivePurpose : null);
    setCompareNotice(null);
  };

  const handleClear = () => {
    clearComparison();
    setCompareNotice(null);
  };

  return (
    <div className="space-y-8">
      {/* Header Card */}
      <section className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8 lg:p-10">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3.5 py-1 text-sm font-medium text-gold-600 dark:text-gold-400">
                <GitCompare className="h-4 w-4 text-gold-500" />
                Side-by-Side Comparison
              </div>
              <span
                className={cn(
                  "rounded-full px-3.5 py-1 text-sm font-semibold",
                  effectivePurpose === "rent"
                    ? "border border-forest-600/30 bg-forest-800/15 text-forest-800 dark:text-emerald-300"
                    : "border border-terracotta-500/30 bg-terracotta-500/15 text-terracotta-600 dark:text-terracotta-300",
                )}
              >
                {effectivePurpose === "rent" ? "Rent Comparison" : "Buy Comparison"}
              </span>
            </div>

            <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-[48px] sm:leading-[1.12]">
              Compare Properties
            </h1>
            <p className="text-[17px] leading-relaxed text-[var(--color-text-body)]">
              Select between 2 and 4{" "}
              {effectivePurpose === "rent" ? "rental homes" : "properties for sale"}{" "}
              to inspect pricing, layouts, amenities, similarities, and key
              differences. Buy and Rent listings are compared separately.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {comparisonIds.length === 0 && (
              <div className="flex items-center rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] p-1">
                <button
                  type="button"
                  onClick={() => {
                    setBrowsePurpose("buy");
                    setSelectedAddId("");
                  }}
                  className={cn(
                    "inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all",
                    browsePurpose === "buy"
                      ? "bg-terracotta-500 text-white shadow-xs"
                      : "text-[var(--color-text-body)]",
                  )}
                >
                  <Building className="h-3.5 w-3.5" />
                  Buy
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setBrowsePurpose("rent");
                    setSelectedAddId("");
                  }}
                  className={cn(
                    "inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all",
                    browsePurpose === "rent"
                      ? "bg-forest-800 text-white shadow-xs"
                      : "text-[var(--color-text-body)]",
                  )}
                >
                  <KeyRound className="h-3.5 w-3.5" />
                  Rent
                </button>
              </div>
            )}

            {comparisonIds.length > 0 && (
              <button
                type="button"
                onClick={handleClear}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2 text-xs font-semibold text-[var(--color-text-title)] transition-colors hover:border-rose-400/50 hover:text-rose-500"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear Selection
              </button>
            )}
          </div>
        </div>

        {/* Add Property Selector */}
        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center">
          <label htmlFor="compare-property-select" className="sr-only">
            Add property to comparison
          </label>
          <select
            id="compare-property-select"
            value={selectedAddId}
            onChange={(e) => setSelectedAddId(e.target.value)}
            disabled={comparisonIds.length >= 4 || allPropertiesQuery.isLoading}
            className="flex-1 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-3 text-sm text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none disabled:opacity-60 transition-colors"
          >
            <option value="">
              {comparisonIds.length >= 4
                ? "Maximum 4 properties selected"
                : allPropertiesQuery.isLoading
                  ? "Loading Dubai property catalog..."
                  : `Select a ${effectivePurpose === "rent" ? "Rent" : "Buy"} property to add...`}
            </option>
            {availableOptions.map((prop) => (
              <option key={prop.id} value={prop.id}>
                {prop.title} — {prop.community} (
                {formatPropertyPriceOrRent(prop)})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={handleAddProperty}
            disabled={!selectedAddId || comparisonIds.length >= 4}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-forest-800 px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-forest-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            Add to Compare
          </button>
        </div>

        {compareNotice && (
          <p role="status" className="mt-3 text-xs font-medium text-amber-700 dark:text-amber-300">
            {compareNotice}
          </p>
        )}

        {/* Active Comparison Badges */}
        {comparisonIds.length > 0 && (
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
              Selected ({comparisonIds.length}/4):
            </span>
            {comparisonIds.map((pid) => {
              const match = (allPropertiesQuery.data ?? []).find(
                (p) => p.id === pid,
              );
              return (
                <span
                  key={pid}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3 py-1 font-mono text-xs text-[var(--color-text-title)]"
                >
                  <span className="max-w-[200px] truncate">
                    {match?.title ?? pid}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleRemoveProperty(pid)}
                    aria-label={`Remove ${pid} from comparison`}
                    className="text-[var(--color-text-subtle)] hover:text-rose-500"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </span>
              );
            })}
          </div>
        )}
      </section>

      {/* Comparison Body */}
      {comparisonIds.length < 2 && (
        <EmptyState
          title="Select At Least 2 Properties"
          description="Use the dropdown above or click 'Compare' on property cards across Discover, Saved, or Recommendations to inspect up to 4 properties side by side."
        />
      )}

      {compareQuery.isError && (
        <ErrorAlert
          title="Unable to generate comparison"
          message={extractApiErrorMessage(compareQuery.error)}
          onRetry={() => void compareQuery.refetch()}
        />
      )}

      {canCompare && compareQuery.isLoading && (
        <div className="h-64 animate-pulse rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)]" />
      )}

      {compareQuery.data && (
        <ComparisonMatrix
          comparison={compareQuery.data}
          onRemoveProperty={handleRemoveProperty}
        />
      )}
    </div>
  );
}
