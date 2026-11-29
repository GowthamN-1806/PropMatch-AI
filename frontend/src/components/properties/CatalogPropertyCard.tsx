import { ArrowUpRight, Bath, BedDouble, MapPin, Maximize2 } from "lucide-react";
import { Link } from "react-router-dom";
import type { Property } from "../../types/property";
import {
  formatBedrooms,
  formatPropertyPriceOrRent,
  formatSqft,
} from "../../utils/formatters";
import { PropertyImage } from "../common/PropertyImage";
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
  const locationLabel = property.location
    .toLowerCase()
    .includes(property.community.toLowerCase())
    ? property.location
    : `${property.community} · ${property.location}`;

  return (
    <article className="group flex h-full flex-col justify-between overflow-hidden rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lg">
      <div>
        {/* 1. Large Property Photograph + 2. Property Type Label + 7. Match Badge */}
        <div className="relative">
          <Link to={`/properties/${encodeURIComponent(property.id)}`} className="block">
            <PropertyImage
              src={property.property_image}
              propertyId={property.id}
              alt={property.title}
              propertyType={property.property_type}
              community={property.community}
              listingPurpose={property.listing_purpose ?? "buy"}
              className="h-56 w-full rounded-none sm:h-60"
            />
          </Link>
          {badgeText && (
            <span className="absolute top-3 right-3 z-20 rounded-lg bg-emerald-900/90 px-3 py-1 text-xs font-semibold text-emerald-100 shadow-sm backdrop-blur-xs">
              {badgeText}
            </span>
          )}
        </div>

        {/* Card Content */}
        <div className="space-y-3.5 p-5 sm:p-6">
          {/* 5. Prominent Purchase Price or Monthly Rental Price */}
          <p className="text-[22px] font-bold tracking-tight text-[var(--color-text-title)]">
            {formatPropertyPriceOrRent(property)}
          </p>

          {/* 3. Property Title & 4. Location/Community */}
          <div className="space-y-1.5">
            <Link
              to={`/properties/${encodeURIComponent(property.id)}`}
              className="group/link block"
            >
              <h3 className="line-clamp-2 font-display text-[21px] font-semibold leading-snug text-[var(--color-text-title)] transition-colors group-hover/link:text-forest-800 dark:group-hover/link:text-gold-400">
                {property.title}
              </h3>
            </Link>

            <p className="flex items-center gap-1.5 text-[15px] text-[var(--color-text-subtle)]">
              <MapPin className="h-4 w-4 shrink-0 text-terracotta-500 dark:text-gold-400" />
              <span className="truncate">{locationLabel}</span>
            </p>
          </div>

          {/* 6. Bedrooms, Bathrooms and Area */}
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-[var(--color-border-card)] pt-3 text-[15px] font-medium text-[var(--color-text-title)]">
            <span className="inline-flex items-center gap-1.5">
              <BedDouble className="h-4 w-4 text-[var(--color-text-subtle)]" />
              {formatBedrooms(property.bedrooms)}
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Bath className="h-4 w-4 text-[var(--color-text-subtle)]" />
              {property.bathrooms} Baths
            </span>
            <span className="inline-flex items-center gap-1.5">
              <Maximize2 className="h-4 w-4 text-[var(--color-text-subtle)]" />
              {formatSqft(property.size_sqft)}
            </span>
          </div>

          {explanation && (
            <p className="line-clamp-2 text-[14px] leading-snug text-[var(--color-text-subtle)]">
              {explanation}
            </p>
          )}
        </div>
      </div>

      {/* 8. Unobtrusive Icon Controls + View Details CTA */}
      <div className="space-y-3 border-t border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/35 px-5 py-4 sm:px-6">
        <FeedbackControls
          propertyId={property.id}
          listingPurpose={property.listing_purpose}
          compact
        />
        <Link
          to={`/properties/${encodeURIComponent(property.id)}`}
          className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-forest-800 px-4 py-2.5 text-[15px] font-semibold text-white transition-colors hover:bg-forest-700 dark:bg-forest-700 dark:hover:bg-forest-600"
        >
          View Details
          <ArrowUpRight className="h-4 w-4" />
        </Link>
      </div>
    </article>
  );
}
