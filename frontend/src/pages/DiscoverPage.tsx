import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { listProperties } from "../services/propertyService";
import { runHybridSearch } from "../services/searchService";
import type { HybridSearchResponse } from "../types/search";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { CatalogPropertyCard } from "../components/properties/CatalogPropertyCard";
import { RankedPropertyCard } from "../components/properties/RankedPropertyCard";
import { ExtractionSummaryBar } from "../components/search/ExtractionSummaryBar";
import { SearchPromptBar } from "../components/search/SearchPromptBar";

export function DiscoverPage() {
  const { userId, latestSearch, setLatestSearch } = useSession();
  const [queryInput, setQueryInput] = useState<string>(
    latestSearch?.query ?? "",
  );
  const [catalogPage, setCatalogPage] = useState<number>(1);

  useEffect(() => {
    if (latestSearch?.query && !queryInput) {
      setQueryInput(latestSearch.query);
    }
  }, [latestSearch, queryInput]);

  const searchMutation = useMutation<HybridSearchResponse, unknown, string>({
    mutationFn: (searchText: string) =>
      runHybridSearch({
        query: searchText,
        user_id: userId,
        top_k: 12,
      }),
    onSuccess: (response) => {
      setLatestSearch(response);
    },
  });

  const catalogQuery = useQuery({
    queryKey: ["discover-catalog", catalogPage],
    queryFn: () => listProperties({ page: catalogPage, page_size: 6 }),
    enabled: !latestSearch && !searchMutation.isPending,
  });

  const handleRunSearch = (text: string) => {
    searchMutation.mutate(text);
  };

  return (
    <div className="space-y-8">
      <SearchPromptBar
        query={queryInput}
        onQueryChange={setQueryInput}
        onSubmit={handleRunSearch}
        isLoading={searchMutation.isPending}
      />

      {searchMutation.isError && (
        <ErrorAlert
          title="Search could not be completed"
          message={extractApiErrorMessage(searchMutation.error)}
          onRetry={() => {
            if (queryInput.trim()) {
              handleRunSearch(queryInput.trim());
            }
          }}
        />
      )}

      {searchMutation.isPending && (
        <div className="space-y-4">
          <p className="text-xs font-medium tracking-wide text-gold-400 uppercase">
            Extracting preferences, applying SQL filters, and scoring matches...
          </p>
          <LoadingSkeleton count={4} />
        </div>
      )}

      {!searchMutation.isPending && latestSearch && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-display text-2xl font-semibold text-warm-50">
              Ranked Property Matches
            </h2>
            <button
              type="button"
              onClick={() => {
                setLatestSearch(null);
                setQueryInput("");
                searchMutation.reset();
              }}
              className="rounded-lg border border-navy-700 bg-navy-900 px-3.5 py-1.5 text-xs font-medium text-warm-200 transition-colors hover:border-gold-500/50 hover:text-gold-400"
            >
              Clear Search &amp; Browse All
            </button>
          </div>

          <ExtractionSummaryBar searchResponse={latestSearch} />

          {latestSearch.results.length === 0 ? (
            <EmptyState
              title="No Properties Matched Explicit Hard Constraints"
              description="No properties in the 150-record synthetic dataset survived your explicit maximum budget and hard constraints. Try increasing your budget or broadening your criteria."
            />
          ) : (
            <div className="grid gap-6 md:grid-cols-2">
              {latestSearch.results.map((item, idx) => (
                <RankedPropertyCard
                  key={item.property.id}
                  result={item}
                  rank={idx + 1}
                />
              ))}
            </div>
          )}
        </div>
      )}

      {!searchMutation.isPending && !latestSearch && (
        <section className="space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="font-display text-2xl font-semibold text-warm-50">
                Explore Synthetic Dubai Inventory
              </h2>
              <p className="mt-1 text-xs text-warm-200/70 sm:text-sm">
                Showing real records from SQLite (
                {catalogQuery.data?.total ?? 150} demo properties across 10
                communities). Run a natural-language search above for ranked
                hybrid matches.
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
              <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
                {(catalogQuery.data?.items ?? []).map((prop) => (
                  <CatalogPropertyCard key={prop.id} property={prop} />
                ))}
              </div>

              {catalogQuery.data && catalogQuery.data.total_pages > 1 && (
                <div className="flex items-center justify-between border-t border-navy-800 pt-5 text-xs text-warm-200/80">
                  <span>
                    Page {catalogQuery.data.page} of{" "}
                    {catalogQuery.data.total_pages}
                  </span>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={catalogPage <= 1}
                      onClick={() => setCatalogPage((p) => Math.max(1, p - 1))}
                      className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 font-medium text-warm-50 disabled:opacity-40"
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      disabled={catalogPage >= catalogQuery.data.total_pages}
                      onClick={() => setCatalogPage((p) => p + 1)}
                      className="rounded-lg border border-navy-700 bg-navy-900 px-3 py-1.5 font-medium text-warm-50 disabled:opacity-40"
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
