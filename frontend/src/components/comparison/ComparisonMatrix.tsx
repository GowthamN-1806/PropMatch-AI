import { Award, CheckCircle2, GitCompare, MapPin, Sparkles, X } from "lucide-react";
import { Link } from "react-router-dom";
import type { ComparisonPropertyItem, PropertyCompareResponse } from "../../types/comparison";
import {
  formatAed,
  formatAnnualRent,
  formatBedrooms,
  formatFurnishing,
  formatLeaseDuration,
  formatMetroDistance,
  formatMonthlyRent,
  formatPaymentFrequency,
  formatPercent,
  formatSqft,
} from "../../utils/formatters";
import { cn } from "../../utils/cn";
import { PropertyImage } from "../common/PropertyImage";

interface ComparisonMatrixProps {
  comparison: PropertyCompareResponse;
  onRemoveProperty?: (propertyId: string) => void;
}

function WinnerTag({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-forest-600/30 bg-forest-800/15 px-2 py-0.5 text-[10px] font-semibold text-forest-800 dark:text-emerald-400">
      <Award className="h-3 w-3" />
      {label}
    </span>
  );
}

function computeInsights(properties: ComparisonPropertyItem[], isRent: boolean): {
  similarities: string[];
  differences: string[];
} {
  const similarities: string[] = [];
  const differences: string[] = [];

  if (properties.length < 2) {
    return { similarities, differences };
  }

  const communities = Array.from(new Set(properties.map((p) => p.community)));
  if (communities.length === 1) {
    similarities.push(`All compared properties are located in ${communities[0]}.`);
  } else {
    differences.push(`Spans ${communities.length} communities: ${communities.join(", ")}.`);
  }

  const types = Array.from(new Set(properties.map((p) => p.property_type)));
  if (types.length === 1) {
    similarities.push(`Uniform property type: ${types[0]}.`);
  } else {
    differences.push(`Mixed property types: ${types.join(", ")}.`);
  }

  // Shared amenities
  const facilitySets = properties.map((p) => new Set(p.nearby_facilities ?? []));
  const sharedAmenities = Array.from(facilitySets[0]).filter((f) =>
    facilitySets.every((s) => s.has(f)),
  );
  if (sharedAmenities.length > 0) {
    similarities.push(`Shared nearby amenities: ${sharedAmenities.slice(0, 3).join(", ")}.`);
  }

  // Price or Rent spread
  if (isRent) {
    const monthlyRents = properties
      .map((p) => p.monthly_rent)
      .filter((v): v is number => v != null && v > 0);
    if (monthlyRents.length >= 2) {
      const minR = Math.min(...monthlyRents);
      const maxR = Math.max(...monthlyRents);
      if (minR === maxR) {
        similarities.push(`Identical monthly rent at ${formatMonthlyRent(minR)}.`);
      } else {
        differences.push(
          `Monthly rent varies by ${formatAed(maxR - minR)}/mo (from ${formatMonthlyRent(minR)} to ${formatMonthlyRent(maxR)}).`,
        );
      }
    }

    const furnishings = Array.from(
      new Set(properties.map((p) => p.furnishing_status).filter(Boolean)),
    );
    if (furnishings.length === 1) {
      similarities.push(`All listings are ${formatFurnishing(furnishings[0])}.`);
    } else if (furnishings.length > 1) {
      differences.push(
        `Furnishing differs: ${furnishings.map((f) => formatFurnishing(f)).join(" vs ")}.`,
      );
    }

    const leases = Array.from(
      new Set(properties.map((p) => p.lease_duration_type).filter(Boolean)),
    );
    if (leases.length === 1) {
      similarities.push(`Same lease duration category: ${formatLeaseDuration(leases[0])}.`);
    } else if (leases.length > 1) {
      differences.push(
        `Lease terms vary: ${leases.map((l) => formatLeaseDuration(l)).join(" vs ")}.`,
      );
    }
  } else {
    const prices = properties
      .map((p) => p.price_aed)
      .filter((v): v is number => v != null && v > 0);
    if (prices.length >= 2) {
      const minP = Math.min(...prices);
      const maxP = Math.max(...prices);
      if (minP === maxP) {
        similarities.push(`Identical asking price at ${formatAed(minP)}.`);
      } else {
        differences.push(
          `Purchase price spread of ${formatAed(maxP - minP)} (${formatAed(minP)} to ${formatAed(maxP)}).`,
        );
      }
    }
  }

  // Size spread
  const sizes = properties
    .map((p) => p.size_sqft)
    .filter((v): v is number => v != null && v > 0);
  if (sizes.length >= 2) {
    const minS = Math.min(...sizes);
    const maxS = Math.max(...sizes);
    if (maxS - minS > 0) {
      differences.push(
        `Built-up area differs by ${(maxS - minS).toLocaleString("en-US")} sq ft (${formatSqft(minS)} to ${formatSqft(maxS)}).`,
      );
    }
  }

  // Metro spread
  const metros = properties
    .map((p) => p.metro_distance_m)
    .filter((v): v is number => v != null && v >= 0);
  if (metros.length >= 2) {
    const minM = Math.min(...metros);
    const maxM = Math.max(...metros);
    if (maxM - minM > 0) {
      differences.push(
        `Metro access ranges from ${formatMetroDistance(minM)} to ${formatMetroDistance(maxM)}.`,
      );
    }
  }

  return { similarities, differences };
}

export function ComparisonMatrix({
  comparison,
  onRemoveProperty,
}: ComparisonMatrixProps) {
  const { properties, winners, verdict } = comparison;
  const isRent = properties.some((p) => p.listing_purpose === "rent");
  const insights = computeInsights(properties, isRent);

  const isWinner = (list: string[] | undefined, id: string) =>
    Boolean(list?.includes(id));

  return (
    <div className="space-y-6">
      {/* Verdict Card */}
      <div className="rounded-2xl border border-forest-600/30 bg-[var(--color-bg-card)] p-5 text-[var(--color-text-body)] shadow-xs">
        <div className="flex items-center gap-2 text-xs font-bold tracking-wider text-forest-700 dark:text-gold-400 uppercase">
          <Sparkles className="h-3.5 w-3.5" />
          Comparison Verdict ({isRent ? "Rent Portfolio" : "Buy Portfolio"})
        </div>
        <p className="mt-2 text-sm leading-relaxed text-[var(--color-text-title)]">
          {verdict}
        </p>
      </div>

      {/* Similarities & Key Differences Summary */}
      {(insights.similarities.length > 0 || insights.differences.length > 0) && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-5 shadow-xs">
            <h2 className="flex items-center gap-2 font-display text-base font-bold text-[var(--color-text-title)]">
              <CheckCircle2 className="h-4 w-4 text-forest-700 dark:text-emerald-400" />
              Shared Similarities
            </h2>
            {insights.similarities.length > 0 ? (
              <ul className="mt-3 space-y-2 text-xs text-[var(--color-text-body)]">
                {insights.similarities.map((item, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-forest-700 dark:bg-emerald-400" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-[var(--color-text-subtle)]">
                These listings differ across community, type, and core specs.
              </p>
            )}
          </div>

          <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-5 shadow-xs">
            <h2 className="flex items-center gap-2 font-display text-base font-bold text-[var(--color-text-title)]">
              <GitCompare className="h-4 w-4 text-terracotta-500 dark:text-gold-400" />
              Key Differences
            </h2>
            {insights.differences.length > 0 ? (
              <ul className="mt-3 space-y-2 text-xs text-[var(--color-text-body)]">
                {insights.differences.map((item, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-terracotta-500 dark:bg-gold-400" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-xs text-[var(--color-text-subtle)]">
                Selected properties share closely aligned specifications.
              </p>
            )}
          </div>
        </div>
      )}

      {/* Side-by-Side Comparison Table */}
      <div className="overflow-x-auto rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] shadow-sm">
        <table className="w-full min-w-[740px] border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70">
              <th className="w-44 px-5 py-4 align-top text-xs font-semibold tracking-wide text-[var(--color-text-subtle)] uppercase">
                Property Overview
              </th>
              {properties.map((prop) => (
                <th key={prop.id} className="min-w-[220px] px-4 py-4 align-top">
                  <div className="space-y-3">
                    <div className="relative">
                      <PropertyImage
                        src={prop.property_image}
                        propertyId={prop.id}
                        alt={prop.title}
                        propertyType={prop.property_type}
                        community={prop.community}
                        listingPurpose={prop.listing_purpose === "rent" ? "rent" : "buy"}
                        className="h-32 w-full rounded-xl"
                      />
                      {onRemoveProperty && (
                        <button
                          type="button"
                          onClick={() => onRemoveProperty(prop.id)}
                          aria-label={`Remove ${prop.title} from comparison`}
                          title="Remove from comparison"
                          className="absolute right-2 bottom-2 z-20 inline-flex h-7 w-7 items-center justify-center rounded-full border border-white/20 bg-charcoal-950/80 text-white transition-colors hover:bg-rose-700"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>

                    <div>
                      <Link
                        to={`/properties/${encodeURIComponent(prop.id)}`}
                        className="font-display text-base font-semibold leading-snug text-[var(--color-text-title)] hover:text-forest-700 dark:hover:text-gold-400 transition-colors"
                      >
                        {prop.title}
                      </Link>
                      <p className="mt-1 flex items-center gap-1 text-xs font-normal text-[var(--color-text-subtle)]">
                        <MapPin className="h-3 w-3 shrink-0 text-gold-500" />
                        <span>{prop.location ?? prop.community}</span>
                      </p>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {isWinner(winners.best_value, prop.id) && (
                        <WinnerTag label="Best Value" />
                      )}
                      {isWinner(winners.best_yield, prop.id) && (
                        <WinnerTag label="Best Yield" />
                      )}
                      {isWinner(winners.lowest_monthly_rent, prop.id) && (
                        <WinnerTag label="Lowest Monthly Rent" />
                      )}
                      {!isWinner(winners.lowest_monthly_rent, prop.id) &&
                        isWinner(winners.lowest_annual_rent, prop.id) && (
                          <WinnerTag label="Lowest Annual Rent" />
                        )}
                      {isWinner(winners.closest_to_metro, prop.id) && (
                        <WinnerTag label="Closest to Metro" />
                      )}
                      {isWinner(winners.quietest, prop.id) && (
                        <WinnerTag label="Quietest" />
                      )}
                    </div>
                  </div>
                </th>
              ))}
            </tr>
          </thead>

          <tbody className="divide-y divide-[var(--color-border-card)]">
            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                Community &amp; Type
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-4 py-3.5 text-xs text-[var(--color-text-title)]">
                  {prop.community} · {prop.property_type}
                </td>
              ))}
            </tr>

            {isRent ? (
              <>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Monthly Rent
                  </td>
                  {properties.map((prop) => {
                    const win = isWinner(winners.lowest_monthly_rent, prop.id);
                    return (
                      <td
                        key={prop.id}
                        className={cn(
                          "px-4 py-3.5 font-semibold",
                          win
                            ? "text-forest-700 dark:text-emerald-400"
                            : "text-[var(--color-text-title)]",
                        )}
                      >
                        {formatMonthlyRent(prop.monthly_rent)}
                        {win && " ★"}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Annual Rent
                  </td>
                  {properties.map((prop) => {
                    const win = isWinner(winners.lowest_annual_rent, prop.id);
                    return (
                      <td
                        key={prop.id}
                        className={cn(
                          "px-4 py-3.5 font-semibold",
                          win
                            ? "text-forest-700 dark:text-emerald-400"
                            : "text-[var(--color-text-title)]",
                        )}
                      >
                        {formatAnnualRent(prop.annual_rent)}
                        {win && " ★"}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Lease Duration
                  </td>
                  {properties.map((prop) => (
                    <td key={prop.id} className="px-4 py-3.5 text-xs text-[var(--color-text-body)]">
                      {formatLeaseDuration(prop.lease_duration_type)}
                      {prop.minimum_lease_months != null && prop.maximum_lease_months != null
                        ? ` (${prop.minimum_lease_months}–${prop.maximum_lease_months} mos)`
                        : ""}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Furnishing Status
                  </td>
                  {properties.map((prop) => (
                    <td key={prop.id} className="px-4 py-3.5 text-xs text-[var(--color-text-body)]">
                      {formatFurnishing(prop.furnishing_status)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Payment &amp; Cheques
                  </td>
                  {properties.map((prop) => (
                    <td key={prop.id} className="px-4 py-3.5 text-xs text-[var(--color-text-body)]">
                      {formatPaymentFrequency(prop.payment_frequency)}
                    </td>
                  ))}
                </tr>
              </>
            ) : (
              <>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Purchase Price
                  </td>
                  {properties.map((prop) => (
                    <td key={prop.id} className="px-4 py-3.5 font-semibold text-[var(--color-text-title)]">
                      {formatAed(prop.price_aed)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Price / Sq Ft
                  </td>
                  {properties.map((prop) => {
                    const win = isWinner(winners.best_value, prop.id);
                    return (
                      <td
                        key={prop.id}
                        className={cn(
                          "px-4 py-3.5 font-mono text-xs",
                          win
                            ? "font-semibold text-forest-700 dark:text-emerald-400"
                            : "text-[var(--color-text-title)]",
                        )}
                      >
                        {prop.price_per_sqft != null && prop.price_per_sqft > 0
                          ? `AED ${Math.round(prop.price_per_sqft).toLocaleString("en-US")}`
                          : "—"}
                        {win && " ★"}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                    Gross Rental Yield
                  </td>
                  {properties.map((prop) => {
                    const win = isWinner(winners.best_yield, prop.id);
                    return (
                      <td
                        key={prop.id}
                        className={cn(
                          "px-4 py-3.5 font-mono text-xs",
                          win
                            ? "font-semibold text-forest-700 dark:text-emerald-400"
                            : "text-[var(--color-text-title)]",
                        )}
                      >
                        {formatPercent(prop.rental_yield)}
                        {win && " ★"}
                      </td>
                    );
                  })}
                </tr>
              </>
            )}

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                Layout
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-4 py-3.5 text-xs text-[var(--color-text-body)]">
                  {formatBedrooms(prop.bedrooms)}
                  {prop.bathrooms != null ? ` · ${prop.bathrooms} BA` : ""}
                </td>
              ))}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                Built-Up Area
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-4 py-3.5 text-xs text-[var(--color-text-body)]">
                  {formatSqft(prop.size_sqft)}
                </td>
              ))}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                Metro Distance
              </td>
              {properties.map((prop) => {
                const win = isWinner(winners.closest_to_metro, prop.id);
                return (
                  <td
                    key={prop.id}
                    className={cn(
                      "px-4 py-3.5 text-xs",
                      win
                        ? "font-semibold text-forest-700 dark:text-emerald-400"
                        : "text-[var(--color-text-body)]",
                    )}
                  >
                    {formatMetroDistance(prop.metro_distance_m)}
                    {win && " ★"}
                  </td>
                );
              })}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                Ambient Noise
              </td>
              {properties.map((prop) => {
                const win = isWinner(winners.quietest, prop.id);
                return (
                  <td
                    key={prop.id}
                    className={cn(
                      "px-4 py-3.5 text-xs",
                      win
                        ? "font-semibold text-forest-700 dark:text-emerald-400"
                        : "text-[var(--color-text-body)]",
                    )}
                  >
                    {prop.noise_level ?? "—"}
                    {win && " ★"}
                  </td>
                );
              })}
            </tr>

            <tr>
              <td className="px-5 py-3.5 align-top text-xs font-semibold text-[var(--color-text-subtle)] uppercase">
                Nearby Amenities
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-4 py-3.5 align-top">
                  {prop.nearby_facilities.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {prop.nearby_facilities.map((facility) => (
                        <span
                          key={facility}
                          className="rounded-md border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-2 py-0.5 text-[11px] text-[var(--color-text-body)]"
                        >
                          {facility}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <span className="text-xs text-[var(--color-text-subtle)]">—</span>
                  )}
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
