import { AlertCircle, ArrowUpRight, CheckCircle2, MapPin, TrainFront } from "lucide-react";
import { Link } from "react-router-dom";
import type { RankedPropertyResult } from "../../types/search";
import {
  formatAed,
  formatBedrooms,
  formatMetroDistance,
  formatPercent,
  formatSqft,
} from "../../utils/formatters";
import { DemoBadge } from "../common/DemoBadge";
import { PropertyPlaceholder } from "../common/PropertyPlaceholder";
import { FeedbackControls } from "../feedback/FeedbackControls";
import { ScoreBreakdownBars } from "./ScoreBreakdownBars";

interface RankedPropertyCardProps {
  result: RankedPropertyResult;
  rank: number;
}

export function RankedPropertyCard({ result, rank }: RankedPropertyCardProps) {
  const {
    property,
    final_score,
    match_percentage,
    component_scores,
    active_weights,
    positive_reasons,
    cautions,
  } = result;

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm transition-shadow duration-200 hover:shadow-md">
      <div className="space-y-5">
        <div className="relative">
          <PropertyPlaceholder
            propertyType={property.property_type}
            community={property.community}
            className="h-36"
          />
          <div className="absolute top-3 right-3 flex items-center gap-2">
            <span className="rounded-lg bg-navy-950/90 px-2.5 py-1 font-mono text-xs font-semibold text-gold-400 shadow-sm">
              #{rank}
            </span>
            <span className="rounded-lg bg-teal-600 px-3 py-1 font-mono text-xs font-semibold text-white shadow-sm">
              {match_percentage.toFixed(1)}% Match
            </span>
          </div>
        </div>

        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            {property.is_demo_data && <DemoBadge />}
            <span className="text-xs font-medium text-ink-400">
              {property.investment_category}
            </span>
          </div>

          <Link
            to={`/properties/${encodeURIComponent(property.id)}`}
            className="group inline-flex items-start gap-1.5 text-left"
          >
            <h3 className="font-display text-xl font-semibold leading-snug text-ink-900 transition-colors group-hover:text-teal-700">
              {property.title}
            </h3>
            <ArrowUpRight className="mt-1 h-4 w-4 shrink-0 text-ink-400 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-teal-700" />
          </Link>

          <p className="flex items-center gap-1.5 text-xs text-ink-600">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-gold-500" />
            <span>{property.location}</span>
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-xl border border-warm-200 bg-white p-3.5 sm:grid-cols-4">
          <div>
            <p className="text-[11px] font-medium text-ink-400 uppercase">Price</p>
            <p className="mt-0.5 text-sm font-semibold text-ink-900">
              {formatAed(property.price_aed)}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium text-ink-400 uppercase">Layout</p>
            <p className="mt-0.5 text-sm font-semibold text-ink-900">
              {formatBedrooms(property.bedrooms)} · {property.bathrooms} BA
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium text-ink-400 uppercase">Size</p>
            <p className="mt-0.5 text-sm font-semibold text-ink-900">
              {formatSqft(property.size_sqft)}
            </p>
          </div>
          <div>
            <p className="text-[11px] font-medium text-ink-400 uppercase">
              Est. Yield
            </p>
            <p className="mt-0.5 font-mono text-sm font-semibold text-teal-700">
              {formatPercent(property.rental_yield)}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-ink-600">
          <span className="inline-flex items-center gap-1.5">
            <TrainFront className="h-3.5 w-3.5 text-teal-600" />
            Metro: {formatMetroDistance(property.metro_distance_m)}
          </span>
          <span>Noise: {property.noise_level}</span>
          <span className="font-mono text-[11px] text-ink-400">
            ID: {property.id}
          </span>
        </div>

        <ScoreBreakdownBars
          finalScore={final_score}
          matchPercentage={match_percentage}
          componentScores={component_scores}
          activeWeights={active_weights}
        />

        <div className="space-y-2.5">
          {positive_reasons.length > 0 && (
            <ul className="space-y-1.5">
              {positive_reasons.map((reason, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2 text-xs leading-relaxed text-ink-700"
                >
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-600" />
                  <span>{reason}</span>
                </li>
              ))}
            </ul>
          )}

          {cautions.map((caution, idx) => (
            <div
              key={idx}
              className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-900"
            >
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
              <span>{caution}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="mt-5 flex flex-col gap-3 border-t border-warm-200 pt-4">
        <FeedbackControls propertyId={property.id} compact />
        <Link
          to={`/properties/${encodeURIComponent(property.id)}`}
          className="inline-flex items-center justify-center rounded-lg border border-navy-900 bg-navy-950 px-4 py-2 text-xs font-medium text-warm-50 transition-colors hover:bg-navy-800"
        >
          View Property Details
        </Link>
      </div>
    </article>
  );
}
