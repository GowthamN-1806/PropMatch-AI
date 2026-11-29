import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { GitCompare, Plus, Trash2, X } from "lucide-react";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { ComparisonMatrix } from "../components/comparison/ComparisonMatrix";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { compareProperties } from "../services/comparisonService";
import { fetchAllPortfolioProperties } from "../services/propertyService";
import { formatAed, formatBedrooms } from "../utils/formatters";

export function ComparePage() {
  const {
    comparisonIds,
    setComparisonIds,
    clearComparison,
    latestSearch,
  } = useSession();
  const [selectedAddId, setSelectedAddId] = useState<string>("");

  const allPropertiesQuery = useQuery({
    queryKey: ["all-portfolio-properties"],
    queryFn: fetchAllPortfolioProperties,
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

  const availableOptions = (allPropertiesQuery.data ?? []).filter(
    (prop) => !comparisonIds.includes(prop.id),
  );

  const handleAddProperty = () => {
    if (!selectedAddId || comparisonIds.length >= 4) {
      return;
    }
    setComparisonIds([...comparisonIds, selectedAddId]);
    setSelectedAddId("");
  };

  const handleRemoveProperty = (idToRemove: string) => {
    setComparisonIds(comparisonIds.filter((id) => id !== idToRemove));
  };

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-navy-800 bg-navy-900/90 p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-navy-950 px-3 py-1 text-[11px] font-medium tracking-[0.14em] text-gold-400 uppercase">
              <GitCompare className="h-3 w-3 text-gold-500" />
              M10 Side-by-Side Comparison
            </div>
            <h1 className="font-display text-3xl font-semibold text-warm-50">
              Compare Properties
            </h1>
            <p className="text-sm text-warm-200/80">
              Select between 2 and 4 properties to inspect price per sq ft,
              rental yield, metro proximity, noise level, and deterministic
              winner flags.
            </p>
          </div>

          {comparisonIds.length > 0 && (
            <button
              type="button"
              onClick={clearComparison}
              className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-950 px-3.5 py-2 text-xs font-medium text-warm-200/80 transition-colors hover:border-rose-400/50 hover:text-rose-300"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Selection
            </button>
          )}
        </div>

        <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center">
          <label htmlFor="compare-property-select" className="sr-only">
            Add property to comparison
          </label>
          <select
            id="compare-property-select"
            value={selectedAddId}
            onChange={(e) => setSelectedAddId(e.target.value)}
            disabled={comparisonIds.length >= 4 || allPropertiesQuery.isLoading}
            className="flex-1 rounded-xl border border-warm-200 bg-warm-50 px-4 py-3 text-sm text-ink-900 focus:border-gold-500 focus:outline-none disabled:opacity-60"
          >
            <option value="">
              {comparisonIds.length >= 4
                ? "Maximum 4 properties selected"
                : allPropertiesQuery.isLoading
                  ? "Loading properties..."
                  : "Select a property to add to comparison..."}
            </option>
            {availableOptions.map((prop) => (
              <option key={prop.id} value={prop.id}>
                {prop.id} · {prop.community} · {formatBedrooms(prop.bedrooms)}{" "}
                {prop.property_type} ({formatAed(prop.price_aed)})
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={handleAddProperty}
            disabled={!selectedAddId || comparisonIds.length >= 4}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-gold-500 px-5 py-3 text-sm font-semibold text-navy-950 transition-colors hover:bg-gold-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Plus className="h-4 w-4" />
            Add ({comparisonIds.length}/4)
          </button>
        </div>

        {comparisonIds.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {comparisonIds.map((pid) => (
              <span
                key={pid}
                className="inline-flex items-center gap-2 rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 font-mono text-xs text-warm-100"
              >
                {pid}
                <button
                  type="button"
                  onClick={() => handleRemoveProperty(pid)}
                  aria-label={`Remove ${pid} from comparison`}
                  className="text-warm-200/60 hover:text-rose-300"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </span>
            ))}
          </div>
        )}
      </section>

      {!canCompare && (
        <EmptyState
          title="Select at least 2 properties to compare"
          description="Use the dropdown above or click 'Compare' on any property card or detail page to add between 2 and 4 properties."
        />
      )}

      {canCompare && compareQuery.isLoading && (
        <div className="h-72 animate-pulse rounded-2xl bg-navy-900" />
      )}

      {canCompare && compareQuery.isError && (
        <ErrorAlert
          title="Comparison failed"
          message={extractApiErrorMessage(compareQuery.error)}
          onRetry={() => void compareQuery.refetch()}
        />
      )}

      {canCompare && compareQuery.data && (
        <ComparisonMatrix comparison={compareQuery.data} />
      )}
    </div>
  );
}
