import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bookmark, Building, Info, KeyRound, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { CatalogPropertyCard } from "../components/properties/CatalogPropertyCard";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { fetchAllPortfolioProperties } from "../services/propertyService";
import type { ListingPurpose } from "../types/property";
import { cn } from "../utils/cn";

export function SavedPropertiesPage() {
  const { savedPropertyIds, userId } = useSession();
  const [purposeFilter, setPurposeFilter] = useState<"all" | ListingPurpose>("all");

  const portfolioQuery = useQuery({
    queryKey: ["all-portfolio-properties"],
    queryFn: () => fetchAllPortfolioProperties(),
    enabled: savedPropertyIds.length > 0,
  });

  const savedProperties = useMemo(() => {
    const savedSet = new Set(savedPropertyIds);
    return (portfolioQuery.data ?? []).filter((prop) => savedSet.has(prop.id));
  }, [portfolioQuery.data, savedPropertyIds]);

  const filteredSaved = useMemo(() => {
    if (purposeFilter === "all") return savedProperties;
    return savedProperties.filter(
      (prop) => (prop.listing_purpose ?? "buy") === purposeFilter,
    );
  }, [savedProperties, purposeFilter]);

  const buyCount = savedProperties.filter(
    (p) => (p.listing_purpose ?? "buy") === "buy",
  ).length;
  const rentCount = savedProperties.filter(
    (p) => p.listing_purpose === "rent",
  ).length;

  return (
    <div className="space-y-8">
      <section className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8 lg:p-10">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3.5 py-1 text-sm font-medium text-gold-600 dark:text-gold-400">
              <Bookmark className="h-4 w-4 text-gold-500" />
              Shortlist &amp; Favourites
            </div>
            <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-[48px] sm:leading-[1.12]">
              Saved Properties
            </h1>
            <p className="text-[17px] leading-relaxed text-[var(--color-text-body)]">
              Your personal shortlist of Dubai homes for sale and rent. Saving a
              property keeps it handy for side-by-side comparison.
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5 text-sm">
            <span className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[var(--color-text-title)]">
              Total Saved:{" "}
              <strong className="text-gold-600 dark:text-gold-400">
                {savedPropertyIds.length}
              </strong>
            </span>
            <span className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[var(--color-text-title)]">
              Buy: <strong>{buyCount}</strong>
            </span>
            <span className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[var(--color-text-title)]">
              Rent: <strong>{rentCount}</strong>
            </span>
          </div>
        </div>

        <div className="mt-6 flex items-start gap-3 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70 px-5 py-4 text-[15px] text-[var(--color-text-body)]">
          <Info className="mt-0.5 h-5 w-5 shrink-0 text-gold-500" />
          <span>
            <strong>Local Session Persistence:</strong> Saved favourites are
            stored in your browser&apos;s local storage (
            <span className="font-mono text-sm">
              {userId ? `${userId.slice(0, 8)}...` : "active"}
            </span>
            ) and are not account-synced across different browsers or devices.
          </span>
        </div>

        {/* Purpose Filter Pills */}
        <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-[var(--color-border-card)] pt-4">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
              Filter Saved:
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
                All ({savedPropertyIds.length})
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
                For Sale ({buyCount})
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
                For Rent ({rentCount})
              </button>
            </div>
          </div>

          <Link
            to="/"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1.5 text-xs font-semibold text-[var(--color-text-title)] transition-colors hover:bg-[var(--color-border-card)]/50"
          >
            <Search className="h-3.5 w-3.5" />
            Discover More Properties
          </Link>
        </div>
      </section>

      {portfolioQuery.isError && (
        <ErrorAlert
          title="Unable to load saved properties"
          message={extractApiErrorMessage(portfolioQuery.error)}
          onRetry={() => void portfolioQuery.refetch()}
        />
      )}

      {savedPropertyIds.length === 0 ? (
        <EmptyState
          title="No Saved Properties Yet"
          description="Click the Save button on any Buy or Rent property card to add it to your local shortlist."
        />
      ) : portfolioQuery.isLoading ? (
        <LoadingSkeleton count={4} />
      ) : filteredSaved.length === 0 ? (
        <EmptyState
          title="No Saved Properties in Selected Category"
          description="Switch the filter above to view your saved listings in the other category."
        />
      ) : (
        <div className="grid w-full gap-5 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
          {filteredSaved.map((prop) => (
            <CatalogPropertyCard key={prop.id} property={prop} />
          ))}
        </div>
      )}
    </div>
  );
}
