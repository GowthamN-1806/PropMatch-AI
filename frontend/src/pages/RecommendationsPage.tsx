import { useQuery } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { Info, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { EmptyState } from "../components/common/EmptyState";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { CatalogPropertyCard } from "../components/properties/CatalogPropertyCard";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { getPersonalizedRecommendations } from "../services/recommendationService";

export function RecommendationsPage() {
  const { userId, isInitializingUser, refreshUserId } = useSession();

  const recsQuery = useQuery({
    queryKey: ["personalized-recommendations", userId],
    queryFn: async () => {
      try {
        return await getPersonalizedRecommendations(userId!, 12);
      } catch (err) {
        if (err instanceof AxiosError && err.response?.status === 404) {
          const newId = await refreshUserId();
          return getPersonalizedRecommendations(newId, 12);
        }
        throw err;
      }
    },
    enabled: Boolean(userId),
  });

  const data = recsQuery.data;

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-navy-800 bg-navy-900/90 p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl space-y-2.5">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-navy-950 px-3 py-1 text-[11px] font-medium tracking-[0.14em] text-gold-400 uppercase">
              <Sparkles className="h-3 w-3 text-gold-500" />
              M12 Personalization Engine
            </div>
            <h1 className="font-display text-3xl font-semibold text-warm-50">
              My Recommendations
            </h1>
            <p className="text-sm leading-relaxed text-warm-200/80">
              Tailored to your anonymous session feedback history. Liking or
              disliking properties updates your 384-dimensional preference
              vector, while bookmarking (Save/Unsave) keeps your shortlist
              separate without skewing taste recommendations.
            </p>
          </div>

          {data && (
            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 text-warm-100">
                Liked: <strong className="text-teal-400">{data.liked_count}</strong>
              </span>
              <span className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 text-warm-100">
                Disliked:{" "}
                <strong className="text-rose-300">{data.disliked_count}</strong>
              </span>
              <span className="rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 text-warm-100">
                Saved: <strong className="text-gold-400">{data.saved_count}</strong>
              </span>
            </div>
          )}
        </div>

        {data && (
          <div className="mt-5 flex items-start gap-2.5 rounded-xl border border-navy-700 bg-navy-950/75 px-4 py-3 text-xs text-warm-200/85">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-gold-400" />
            <div>
              {data.is_cold_start ? (
                <span>
                  <strong>Cold-Start Mode:</strong> You haven&apos;t reacted with
                  Like or Dislike yet. Showing top high-yield synthetic
                  properties until you submit reaction feedback.
                </span>
              ) : (
                <span>
                  <strong>Personalized Mode Active:</strong> Ranked by cosine
                  similarity to your preference vector (capped at 10% weight in
                  hybrid search).
                  {data.excluded_disliked_ids.length > 0 && (
                    <>
                      {" "}
                      Excluded disliked properties:{" "}
                      <span className="font-mono text-warm-50">
                        {data.excluded_disliked_ids.join(", ")}
                      </span>
                      .
                    </>
                  )}
                </span>
              )}
            </div>
          </div>
        )}
      </section>

      {recsQuery.isError && (
        <ErrorAlert
          title="Unable to load personalized recommendations"
          message={extractApiErrorMessage(recsQuery.error)}
          onRetry={() => void recsQuery.refetch()}
        />
      )}

      {isInitializingUser || recsQuery.isLoading ? (
        <LoadingSkeleton count={4} />
      ) : data && data.recommendations.length === 0 ? (
        <EmptyState
          title="No Recommendations Available"
          description="All matching properties may have been disliked. Try exploring properties on the Discover page."
          action={
            <Link
              to="/"
              className="rounded-lg bg-gold-500 px-4 py-2 text-xs font-semibold text-navy-950"
            >
              Go to Discover
            </Link>
          }
        />
      ) : (
        <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {(data?.recommendations ?? []).map((item) => (
            <CatalogPropertyCard
              key={item.property.id}
              property={item.property}
              badgeText={`${item.match_percentage.toFixed(1)}%`}
              explanation={item.explanation}
            />
          ))}
        </div>
      )}
    </div>
  );
}
