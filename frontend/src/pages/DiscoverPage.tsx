import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router-dom";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { listProperties } from "../services/propertyService";
import { runHybridSearch } from "../services/searchService";
import type { ListingPurpose } from "../types/property";
import type { HybridSearchResponse } from "../types/search";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { CatalogPropertyCard } from "../components/properties/CatalogPropertyCard";
import { RankedPropertyCard } from "../components/properties/RankedPropertyCard";
import { ExtractionSummaryBar } from "../components/search/ExtractionSummaryBar";
import {
  SearchPromptBar,
  type StructuredFiltersState,
} from "../components/search/SearchPromptBar";

const INITIAL_FILTERS: StructuredFiltersState = {
  community: "",
  propertyType: "",
  bedrooms: "",
  bathrooms: "",
  minPrice: "",
  maxPrice: "",
  rentalPeriod: "monthly",
  minRent: "",
  maxRent: "",
  leaseDuration: "",
  furnishing: "",
  paymentFrequency: "",
};

export function DiscoverPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlPurpose = searchParams.get("purpose");

  const { userId, latestSearch, setLatestSearch, activePurpose, setActivePurpose } =
    useSession();
  const [queryInput, setQueryInput] = useState<string>(
    latestSearch?.query ?? "",
  );
  const [catalogPage, setCatalogPage] = useState<number>(1);
  const [filters, setFilters] = useState<StructuredFiltersState>(INITIAL_FILTERS);

  useEffect(() => {
    if (urlPurpose === "buy" || urlPurpose === "rent") {
      if (urlPurpose !== activePurpose) {
        setActivePurpose(urlPurpose);
        setCatalogPage(1);
      }
      if (latestSearch?.listing_purpose && latestSearch.listing_purpose !== urlPurpose) {
        setLatestSearch(null);
        setQueryInput("");
      }
    }
  }, [urlPurpose, activePurpose, setActivePurpose, latestSearch, setLatestSearch]);

  useEffect(() => {
    if (latestSearch?.query && !queryInput) {
      setQueryInput(latestSearch.query);
    }
  }, [latestSearch, queryInput]);

  const searchMutation = useMutation<
    HybridSearchResponse,
    unknown,
    { queryText: string; purpose: ListingPurpose }
  >({
    mutationFn: ({ queryText, purpose }) =>
      runHybridSearch({
        query: queryText,
        listing_purpose: purpose,
        user_id: userId,
        top_k: 12,
      }),
    onSuccess: (response) => {
      setLatestSearch(response);
      if (response.listing_purpose) {
        setActivePurpose(response.listing_purpose);
      }
    },
  });

  const catalogQuery = useQuery({
    queryKey: [
      "discover-catalog",
      activePurpose,
      catalogPage,
      filters.community,
      filters.propertyType,
      filters.bedrooms,
      filters.bathrooms,
      filters.minPrice,
      filters.maxPrice,
      filters.rentalPeriod,
      filters.minRent,
      filters.maxRent,
      filters.leaseDuration,
      filters.furnishing,
      filters.paymentFrequency,
    ],
    queryFn: () => {
      const isRent = activePurpose === "rent";
      return listProperties({
        page: catalogPage,
        page_size: 8,
        listing_purpose: activePurpose,
        community: filters.community || undefined,
        property_type: filters.propertyType || undefined,
        bedrooms: filters.bedrooms !== "" ? Number(filters.bedrooms) : undefined,
        bathrooms: filters.bathrooms !== "" ? Number(filters.bathrooms) : undefined,
        min_price: !isRent && filters.minPrice ? Number(filters.minPrice) : undefined,
        max_price: !isRent && filters.maxPrice ? Number(filters.maxPrice) : undefined,
        min_monthly_rent:
          isRent && filters.rentalPeriod === "monthly" && filters.minRent
            ? Number(filters.minRent)
            : undefined,
        max_monthly_rent:
          isRent && filters.rentalPeriod === "monthly" && filters.maxRent
            ? Number(filters.maxRent)
            : undefined,
        min_annual_rent:
          isRent && filters.rentalPeriod === "annual" && filters.minRent
            ? Number(filters.minRent)
            : undefined,
        max_annual_rent:
          isRent && filters.rentalPeriod === "annual" && filters.maxRent
            ? Number(filters.maxRent)
            : undefined,
        lease_duration_type: isRent && filters.leaseDuration ? filters.leaseDuration : undefined,
        furnishing_status: isRent && filters.furnishing ? filters.furnishing : undefined,
        payment_frequency: isRent && filters.paymentFrequency ? filters.paymentFrequency : undefined,
      });
    },
    enabled: !latestSearch && !searchMutation.isPending,
  });

  const handlePurposeChange = (purpose: ListingPurpose) => {
    setActivePurpose(purpose);
    setCatalogPage(1);
    if (urlPurpose) {
      setSearchParams({ purpose });
    }
    if (latestSearch) {
      setLatestSearch(null);
      setQueryInput("");
    }
  };

  const handleRunSearch = (text: string, purpose: ListingPurpose) => {
    searchMutation.mutate({ queryText: text, purpose });
  };

  const handleResetFilters = () => {
    setFilters(INITIAL_FILTERS);
    setCatalogPage(1);
  };

  return (
    <div className="space-y-10">
      {/* Search Prompt Bar with Purpose Toggle & Horizontal Filters */}
      <SearchPromptBar
        query={queryInput}
        listingPurpose={activePurpose}
        onPurposeChange={handlePurposeChange}
        onQueryChange={setQueryInput}
        onSubmit={handleRunSearch}
        isLoading={searchMutation.isPending}
        filters={filters}
        onFiltersChange={(next) => {
          setFilters(next);
          setCatalogPage(1);
        }}
        onResetFilters={handleResetFilters}
      />

      {searchMutation.isError && (
        <ErrorAlert
          title="Search could not be completed"
          message={extractApiErrorMessage(searchMutation.error)}
          onRetry={() => {
            if (queryInput.trim()) {
              handleRunSearch(queryInput.trim(), activePurpose);
            }
          }}
        />
      )}

      {searchMutation.isPending && (
        <div className="space-y-4">
          <p className="text-sm font-semibold tracking-wide text-forest-700 dark:text-gold-400">
            Extracting preferences, applying SQL filters, and scoring matches...
          </p>
          <LoadingSkeleton count={4} />
        </div>
      )}

      {/* Active Natural Language Search Results */}
      {!searchMutation.isPending && latestSearch && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h2 className="font-display text-3xl font-bold text-[var(--color-text-title)] sm:text-[34px]">
                Ranked Property Matches
              </h2>
              <p className="mt-1 text-[16px] text-[var(--color-text-subtle)]">
                Matched to your lifestyle, budget, and neighborhood priorities.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setLatestSearch(null);
                setQueryInput("");
                searchMutation.reset();
              }}
              className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-2 text-[15px] font-semibold text-[var(--color-text-title)] transition-colors hover:bg-[var(--color-border-card)]/40"
            >
              Clear Search &amp; Browse All
            </button>
          </div>

          <ExtractionSummaryBar searchResponse={latestSearch} />

          {latestSearch.results.length === 0 ? (
            <EmptyState
              title="No Properties Matched Explicit Hard Constraints"
              description="No properties in the dataset matched your maximum budget and strict criteria. Try increasing your budget or broadening your filters."
            />
          ) : (
            <div className="grid w-full gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
              {latestSearch.results.map((item) => (
                <RankedPropertyCard key={item.property.id} result={item} />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Structured / Browsable Inventory Catalog */}
      {!searchMutation.isPending && !latestSearch && (
        <section className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-3xl font-bold text-[var(--color-text-title)] sm:text-[34px]">
                {activePurpose === "rent"
                  ? "Homes for Rent in Dubai"
                  : "Properties for Sale in Dubai"}
              </h2>
              <p className="mt-1 text-[17px] text-[var(--color-text-subtle)]">
                Showing {catalogQuery.data?.total ?? 150}{" "}
                {activePurpose === "rent" ? "rental residences" : "properties for sale"}{" "}
                across 10 Dubai communities.
              </p>
            </div>
          </div>

          {catalogQuery.isError && (
            <ErrorAlert
              title="Unable to load property inventory"
              message={extractApiErrorMessage(catalogQuery.error)}
              onRetry={() => void catalogQuery.refetch()}
            />
          )}

          {catalogQuery.isLoading ? (
            <LoadingSkeleton count={4} />
          ) : (
            <>
              {catalogQuery.data?.items.length === 0 ? (
                <EmptyState
                  title="No Properties Match Current Filters"
                  description="Try adjusting your location, property type, or budget filters to view available listings."
                />
              ) : (
                <div className="grid w-full gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
                  {(catalogQuery.data?.items ?? []).map((prop) => (
                    <CatalogPropertyCard key={prop.id} property={prop} />
                  ))}
                </div>
              )}

              {catalogQuery.data && catalogQuery.data.total_pages > 1 && (
                <div className="flex items-center justify-between border-t border-[var(--color-border-card)] pt-6 text-[15px] text-[var(--color-text-body)]">
                  <span>
                    Page {catalogQuery.data.page} of {catalogQuery.data.total_pages} (
                    {catalogQuery.data.total} properties)
                  </span>
                  <div className="flex gap-3">
                    <button
                      type="button"
                      disabled={catalogPage <= 1}
                      onClick={() => setCatalogPage((p) => Math.max(1, p - 1))}
                      className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-2 text-[15px] font-semibold text-[var(--color-text-title)] disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={catalogPage >= catalogQuery.data.total_pages}
                      onClick={() => setCatalogPage((p) => p + 1)}
                      className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-2 text-[15px] font-semibold text-[var(--color-text-title)] disabled:opacity-40"
                    >
                      Next
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      )}
    </div>
  );
}
