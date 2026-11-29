import { ArrowUpRight, MapPin, TrainFront } from "lucide-react";
import { Link } from "react-router-dom";
import type { Property } from "../../types/property";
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

interface CatalogPropertyCardProps {
  property: Property;
  badgeText?: string;
  explanation?: string;
}

export function CatalogPropertyCard({
  property,
  badgeText,
  explanation,
}: CatalogPropertyCardProps) {
  return (
    <article className="flex flex-col justify-between rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm transition-shadow duration-200 hover:shadow-md">
      <div className="space-y-4">
        <div className="relative">
          <PropertyPlaceholder
            propertyType={property.property_type}
            community={property.community}
            className="h-32"
          />
          {badgeText && (
            <span className="absolute top-3 right-3 rounded-lg bg-teal-600 px-3 py-1 font-mono text-xs font-semibold text-white shadow-sm">
              {badgeText}
            </span>
          )}
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            {property.is_demo_data && <DemoBadge />}
            <span className="font-mono text-[11px] text-ink-400">
              {property.id}
            </span>
          </div>

          <Link
            to={`/properties/${encodeURIComponent(property.id)}`}
            className="group inline-flex items-start gap-1"
          >
            <h3 className="font-display text-lg font-semibold leading-snug text-ink-900 group-hover:text-teal-700">
              {property.title}
            </h3>
            <ArrowUpRight className="mt-1 h-4 w-4 shrink-0 text-ink-400 group-hover:text-teal-700" />
          </Link>

          <p className="flex items-center gap-1.5 text-xs text-ink-600">
            <MapPin className="h-3.5 w-3.5 shrink-0 text-gold-500" />
            <span>{property.location}</span>
          </p>
        </div>

        <div className="grid grid-cols-2 gap-3 rounded-xl border border-warm-200 bg-white p-3 text-xs sm:grid-cols-4">
          <div>
            <p className="text-[10px] font-medium text-ink-400 uppercase">Price</p>
            <p className="mt-0.5 font-semibold text-ink-900">
              {formatAed(property.price_aed)}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-medium text-ink-400 uppercase">Layout</p>
            <p className="mt-0.5 font-semibold text-ink-900">
              {formatBedrooms(property.bedrooms)} · {property.bathrooms} BA
            </p>
          </div>
          <div>
            <p className="text-[10px] font-medium text-ink-400 uppercase">Size</p>
            <p className="mt-0.5 font-semibold text-ink-900">
              {formatSqft(property.size_sqft)}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-medium text-ink-400 uppercase">Yield</p>
            <p className="mt-0.5 font-mono font-semibold text-teal-700">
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
        </div>

        {explanation && (
          <p className="rounded-lg border border-warm-200 bg-warm-100/80 px-3 py-2 text-xs leading-relaxed text-ink-700">
            {explanation}
          </p>
        )}
      </div>

      <div className="mt-5 flex flex-col gap-3 border-t border-warm-200 pt-4">
        <FeedbackControls propertyId={property.id} compact />
        <Link
          to={`/properties/${encodeURIComponent(property.id)}`}
          className="inline-flex items-center justify-center rounded-lg border border-navy-900 bg-navy-950 px-4 py-2 text-xs font-medium text-warm-50 transition-colors hover:bg-navy-800"
        >
          View Details
        </Link>
      </div>
    </article>
  );
}
