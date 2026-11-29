import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  MapPin,
  TrainFront,
  Volume2,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { DemoBadge } from "../components/common/DemoBadge";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { PropertyPlaceholder } from "../components/common/PropertyPlaceholder";
import { FeedbackControls } from "../components/feedback/FeedbackControls";
import { InvestmentInsightsPanel } from "../components/properties/InvestmentInsightsPanel";
import { ScoreBreakdownBars } from "../components/properties/ScoreBreakdownBars";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { getPropertyById } from "../services/propertyService";
import {
  formatAed,
  formatBedrooms,
  formatMetroDistance,
  formatPercent,
  formatPricePerSqft,
  formatSqft,
} from "../utils/formatters";

export function PropertyDetailsPage() {
  const { propertyId = "" } = useParams<{ propertyId: string }>();
  const { getRankedResultForProperty } = useSession();

  const propertyQuery = useQuery({
    queryKey: ["property-detail", propertyId],
    queryFn: () => getPropertyById(propertyId),
    enabled: Boolean(propertyId),
  });

  const rankedContext = propertyId
    ? getRankedResultForProperty(propertyId)
    : undefined;

  if (propertyQuery.isLoading) {
    return (
      <div className="space-y-6 animate-pulse">
        <div className="h-8 w-40 rounded bg-navy-800" />
        <div className="h-80 rounded-2xl bg-navy-900" />
      </div>
    );
  }

  if (propertyQuery.isError || !propertyQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-gold-400 hover:text-gold-500"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Discover
        </Link>
        <ErrorAlert
          title="Property could not be loaded"
          message={extractApiErrorMessage(propertyQuery.error)}
          onRetry={() => void propertyQuery.refetch()}
        />
      </div>
    );
  }

  const prop = propertyQuery.data;

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-gold-400 transition-colors hover:text-gold-500"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Discover
        </Link>
        <span className="font-mono text-xs text-warm-200/65">
          Property ID: {prop.id}
        </span>
      </div>

      <section className="rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm sm:p-8">
        <div className="grid gap-6 lg:grid-cols-5">
          <div className="lg:col-span-2">
            <PropertyPlaceholder
              propertyType={prop.property_type}
              community={prop.community}
              className="h-full min-h-[210px]"
            />
          </div>

          <div className="space-y-5 lg:col-span-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              {prop.is_demo_data && <DemoBadge />}
              {rankedContext && (
                <span className="rounded-lg bg-teal-600 px-3 py-1 font-mono text-xs font-semibold text-white">
                  {rankedContext.match_percentage.toFixed(1)}% Match
                </span>
              )}
            </div>

            <div>
              <h1 className="font-display text-2xl font-semibold text-ink-900 sm:text-3xl">
                {prop.title}
              </h1>
              <p className="mt-2 flex items-center gap-1.5 text-sm text-ink-600">
                <MapPin className="h-4 w-4 shrink-0 text-gold-500" />
                <span>
                  {prop.community} · {prop.location}
                </span>
              </p>
            </div>

            <div className="grid grid-cols-2 gap-3 rounded-xl border border-warm-200 bg-white p-4 sm:grid-cols-3">
              <div>
                <p className="text-[11px] font-medium text-ink-400 uppercase">
                  Price
                </p>
                <p className="mt-1 text-base font-semibold text-ink-900">
                  {formatAed(prop.price_aed)}
                </p>
                <p className="text-[11px] text-ink-500">
                  {formatPricePerSqft(prop.price_aed, prop.size_sqft)}
                </p>
              </div>
              <div>
                <p className="text-[11px] font-medium text-ink-400 uppercase">
                  Bedrooms &amp; Baths
                </p>
                <p className="mt-1 text-base font-semibold text-ink-900">
                  {formatBedrooms(prop.bedrooms)} · {prop.bathrooms} Baths
                </p>
                <p className="text-[11px] text-ink-500">{prop.property_type}</p>
              </div>
              <div>
                <p className="text-[11px] font-medium text-ink-400 uppercase">
                  Size
                </p>
                <p className="mt-1 text-base font-semibold text-ink-900">
                  {formatSqft(prop.size_sqft)}
                </p>
                <p className="text-[11px] text-ink-500">
                  Yield: {formatPercent(prop.rental_yield)}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap gap-5 text-xs text-ink-700">
              <span className="inline-flex items-center gap-1.5">
                <TrainFront className="h-4 w-4 text-teal-600" />
                Metro Distance: {formatMetroDistance(prop.metro_distance_m)}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Volume2 className="h-4 w-4 text-gold-500" />
                Ambient Noise: {prop.noise_level}
              </span>
            </div>

            <div className="border-t border-warm-200 pt-4">
              <FeedbackControls propertyId={prop.id} />
            </div>
          </div>
        </div>
      </section>

      {rankedContext && (
        <section className="space-y-4 rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm sm:p-7">
          <div>
            <p className="text-xs font-semibold tracking-[0.14em] text-teal-700 uppercase">
              Active Search Match Explanation
            </p>
            <h2 className="mt-1 font-display text-xl font-semibold text-ink-900">
              Why This Property Matches
            </h2>
          </div>

          <ScoreBreakdownBars
            finalScore={rankedContext.final_score}
            matchPercentage={rankedContext.match_percentage}
            componentScores={rankedContext.component_scores}
            activeWeights={rankedContext.active_weights}
          />

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-xl border border-warm-200 bg-white p-4">
              <p className="text-xs font-semibold text-ink-700 uppercase">
                Positive Highlights
              </p>
              <ul className="space-y-2">
                {rankedContext.positive_reasons.map((reason, idx) => (
                  <li
                    key={idx}
                    className="flex items-start gap-2 text-xs leading-relaxed text-ink-700"
                  >
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-600" />
                    <span>{reason}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2 rounded-xl border border-warm-200 bg-white p-4">
              <p className="text-xs font-semibold text-ink-700 uppercase">
                Considerations &amp; Cautions
              </p>
              {rankedContext.cautions.length > 0 ? (
                <ul className="space-y-2">
                  {rankedContext.cautions.map((caution, idx) => (
                    <li
                      key={idx}
                      className="flex items-start gap-2 text-xs leading-relaxed text-amber-900"
                    >
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                      <span>{caution}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-ink-500">
                  No weak component flags or relaxed hard filters triggered for
                  this property.
                </p>
              )}
            </div>
          </div>
        </section>
      )}

      <section className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm lg:col-span-2">
          <h2 className="font-display text-xl font-semibold text-ink-900">
            Lifestyle &amp; Neighborhood Profile
          </h2>
          <p className="mt-3 text-sm leading-relaxed text-ink-700">
            {prop.lifestyle_description}
          </p>
        </div>

        <div className="rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm">
          <h2 className="font-display text-xl font-semibold text-ink-900">
            Nearby Facilities
          </h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {prop.nearby_facilities.map((facility) => (
              <span
                key={facility}
                className="rounded-lg border border-warm-200 bg-white px-3 py-1.5 text-xs font-medium text-ink-800"
              >
                {facility}
              </span>
            ))}
          </div>
        </div>
      </section>

      <InvestmentInsightsPanel property={prop} />
    </div>
  );
}
