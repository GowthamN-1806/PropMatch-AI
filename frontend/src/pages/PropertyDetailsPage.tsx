import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowLeft,
  Bot,
  Calendar,
  CheckCircle2,
  Coins,
  CreditCard,
  Mail,
  MapPin,
  Sofa,
  Sparkles,
  TrainFront,
  Volume2,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { DemoBadge } from "../components/common/DemoBadge";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { PropertyImage } from "../components/common/PropertyImage";
import { FeedbackControls } from "../components/feedback/FeedbackControls";
import { InvestmentInsightsPanel } from "../components/properties/InvestmentInsightsPanel";
import { ScoreBreakdownBars } from "../components/properties/ScoreBreakdownBars";
import { useAuth } from "../context/AuthContext";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { sendPropertySummaryEmail } from "../services/authService";
import { getPropertyById } from "../services/propertyService";
import {
  formatAnnualRent,
  formatBedrooms,
  formatFurnishing,
  formatLeaseDuration,
  formatMetroDistance,
  formatPaymentFrequency,
  formatPercent,
  formatPricePerSqft,
  formatPropertyPriceOrRent,
  formatSqft,
} from "../utils/formatters";

export function PropertyDetailsPage() {
  const { propertyId = "" } = useParams<{ propertyId: string }>();
  const { getRankedResultForProperty, latestSearch } = useSession();
  const { isAuthenticated, sessionToken } = useAuth();
  const [emailStatus, setEmailStatus] = useState<string | null>(null);
  const [isEmailingSummary, setIsEmailingSummary] = useState(false);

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
        <div className="h-8 w-40 rounded bg-[var(--color-border-card)]" />
        <div className="h-96 rounded-2xl bg-[var(--color-bg-card)]" />
      </div>
    );
  }

  if (propertyQuery.isError || !propertyQuery.data) {
    return (
      <div className="space-y-4">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-forest-700 hover:text-forest-800 dark:text-gold-400"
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
  const isRent = prop.listing_purpose === "rent";
  const activeRelaxedFilters = rankedContext ? (latestSearch?.relaxed_filters ?? []) : [];

  return (
    <div className="space-y-8">
      {/* Top Breadcrumb & ID */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-forest-700 hover:text-forest-800 dark:text-gold-400 transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Discover
        </Link>
        <div className="flex items-center gap-3">
          <Link
            to={`/assistant?propertyId=${encodeURIComponent(prop.id)}`}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-1.5 text-xs font-semibold text-[var(--color-text-title)] hover:bg-[var(--color-border-card)]/50 transition-colors"
          >
            <Bot className="h-3.5 w-3.5 text-forest-700 dark:text-gold-400" />
            Ask Assistant About This Property
          </Link>
          <span className="font-mono text-xs text-[var(--color-text-subtle)]">
            ID: {prop.id}
          </span>
        </div>
      </div>

      {/* Hero Showcase Card */}
      <section className="overflow-hidden rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8">
        <div className="grid gap-8 lg:grid-cols-5">
          {/* Photo Showcase Container */}
          <div className="lg:col-span-2">
            <PropertyImage
              src={prop.property_image}
              propertyId={prop.id}
              alt={prop.title}
              propertyType={prop.property_type}
              community={prop.community}
              listingPurpose={prop.listing_purpose ?? "buy"}
              matchPercentage={rankedContext?.match_percentage}
              className="h-80 w-full rounded-2xl sm:h-[420px]"
            />
          </div>

          {/* Details & Specs */}
          <div className="space-y-6 lg:col-span-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                {prop.is_demo_data && <DemoBadge />}
                <span className="rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3 py-1 text-sm font-medium text-[var(--color-text-subtle)]">
                  {isRent ? "Rental Residence" : "Freehold Property"}
                </span>
              </div>
              {rankedContext && (
                <span className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-800 px-3.5 py-1.5 text-sm font-bold text-white shadow-xs">
                  <Sparkles className="h-4 w-4 text-emerald-300" />
                  {Math.round(rankedContext.match_percentage)}% Match ({rankedContext.match_percentage.toFixed(1)}%)
                </span>
              )}
            </div>

            <div>
              <h1 className="font-display text-3xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-4xl lg:text-[42px] lg:leading-[1.15]">
                {prop.title}
              </h1>
              <p className="mt-2.5 flex items-center gap-2 text-[17px] text-[var(--color-text-subtle)]">
                <MapPin className="h-5 w-5 shrink-0 text-terracotta-500 dark:text-gold-400" />
                <span>
                  {prop.community} · {prop.location}
                </span>
              </p>
            </div>

            {/* Price & Primary Specs Grid */}
            <div className="grid grid-cols-1 gap-4 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/60 p-5 sm:grid-cols-3">
              <div>
                <p className="text-sm font-medium text-[var(--color-text-subtle)]">
                  {isRent ? "Rental Rate" : "Asking Price"}
                </p>
                <p className="mt-1 text-2xl font-bold text-[var(--color-text-title)]">
                  {formatPropertyPriceOrRent(prop)}
                </p>
                <p className="mt-0.5 text-sm text-[var(--color-text-subtle)]">
                  {isRent
                    ? prop.annual_rent && prop.monthly_rent
                      ? `Annual: ${formatAnnualRent(prop.annual_rent)}`
                      : "Verified rental rate"
                    : formatPricePerSqft(prop.price_aed, prop.size_sqft)}
                </p>
              </div>

              <div>
                <p className="text-sm font-medium text-[var(--color-text-subtle)]">
                  Layout &amp; Type
                </p>
                <p className="mt-1 text-xl font-bold text-[var(--color-text-title)]">
                  {formatBedrooms(prop.bedrooms)} · {prop.bathrooms} Baths
                </p>
                <p className="mt-0.5 text-sm text-[var(--color-text-subtle)]">{prop.property_type}</p>
              </div>

              <div>
                <p className="text-sm font-medium text-[var(--color-text-subtle)]">
                  {isRent ? "Lease Duration" : "Area & Yield"}
                </p>
                <p className="mt-1 text-xl font-bold text-[var(--color-text-title)]">
                  {isRent
                    ? formatLeaseDuration(prop.lease_duration_type)
                    : formatSqft(prop.size_sqft)}
                </p>
                <p className="mt-0.5 text-sm text-[var(--color-text-subtle)]">
                  {isRent
                    ? `Area: ${formatSqft(prop.size_sqft)}`
                    : `Gross Yield: ${formatPercent(prop.rental_yield)}`}
                </p>
              </div>
            </div>

            {/* Rental Lease Specific Attributes Panel */}
            {isRent && (
              <div className="grid grid-cols-2 gap-3 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-4 sm:grid-cols-4">
                <div>
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--color-text-subtle)] uppercase">
                    <Sofa className="h-3.5 w-3.5 text-forest-700 dark:text-gold-400" />
                    Furnishing
                  </div>
                  <p className="mt-1 text-xs font-semibold text-[var(--color-text-title)]">
                    {formatFurnishing(prop.furnishing_status)}
                  </p>
                </div>

                <div>
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--color-text-subtle)] uppercase">
                    <CreditCard className="h-3.5 w-3.5 text-forest-700 dark:text-gold-400" />
                    Payment Cheques
                  </div>
                  <p className="mt-1 text-xs font-semibold text-[var(--color-text-title)]">
                    {formatPaymentFrequency(prop.payment_frequency)}
                  </p>
                </div>

                <div>
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--color-text-subtle)] uppercase">
                    <Calendar className="h-3.5 w-3.5 text-forest-700 dark:text-gold-400" />
                    Lease Term
                  </div>
                  <p className="mt-1 text-xs font-semibold text-[var(--color-text-title)]">
                    {prop.minimum_lease_months != null && prop.maximum_lease_months != null
                      ? `${prop.minimum_lease_months} to ${prop.maximum_lease_months} months`
                      : "Standard UAE Tenancy"}
                  </p>
                </div>

                <div>
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold text-[var(--color-text-subtle)] uppercase">
                    <Coins className="h-3.5 w-3.5 text-forest-700 dark:text-gold-400" />
                    Security Deposit
                  </div>
                  <p className="mt-1 text-xs font-semibold text-[var(--color-text-title)]">
                    {prop.furnishing_status === "furnished" ? "10% (Furnished)" : "5% (Standard)"}
                  </p>
                </div>
              </div>
            )}

            {/* Accessibility & Environment */}
            <div className="flex flex-wrap gap-5 text-xs text-[var(--color-text-body)]">
              <span className="inline-flex items-center gap-1.5">
                <TrainFront className="h-4 w-4 text-forest-700 dark:text-emerald-400" />
                Metro Distance: {formatMetroDistance(prop.metro_distance_m)}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <Volume2 className="h-4 w-4 text-gold-500" />
                Ambient Noise: {prop.noise_level}
              </span>
            </div>

            {/* Feedback Controls (Like, Dislike, Save/Compare) */}
            <div className="space-y-3 border-t border-[var(--color-border-card)] pt-4">
              <FeedbackControls
                propertyId={prop.id}
                listingPurpose={prop.listing_purpose}
              />
              <div className="flex flex-wrap items-center gap-3">
                {isAuthenticated && sessionToken ? (
                  <button
                    type="button"
                    disabled={isEmailingSummary}
                    onClick={async () => {
                      setIsEmailingSummary(true);
                      setEmailStatus(null);
                      try {
                        const res = await sendPropertySummaryEmail(sessionToken, {
                          property_id: prop.id,
                        });
                        setEmailStatus(res.message);
                      } catch (err) {
                        setEmailStatus(extractApiErrorMessage(err));
                      } finally {
                        setIsEmailingSummary(false);
                      }
                    }}
                    className="inline-flex items-center gap-2 rounded-full border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-xs font-semibold text-[var(--color-text-title)] transition-colors hover:border-forest-800 disabled:opacity-60"
                  >
                    <Mail className="h-3.5 w-3.5 text-forest-800 dark:text-gold-400" />
                    {isEmailingSummary ? "Sending Summary..." : "Email Property Summary"}
                  </button>
                ) : (
                  <Link
                    to="/signin"
                    className="inline-flex items-center gap-2 rounded-full border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-xs font-semibold text-[var(--color-text-title)] transition-colors hover:border-forest-800"
                  >
                    <Mail className="h-3.5 w-3.5 text-forest-800 dark:text-gold-400" />
                    Sign in to Email Summary
                  </Link>
                )}
                {emailStatus && (
                  <span className="text-xs font-medium text-forest-800 dark:text-gold-400">
                    {emailStatus}
                  </span>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Match Breakdown & Grounded Explanations (when from active search) */}
      {rankedContext && (
        <section className="space-y-4 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-7">
          <div>
            <p className="text-xs font-bold tracking-wider text-forest-700 dark:text-gold-400 uppercase">
              Active Search Match Explanation
            </p>
            <h2 className="mt-1 font-display text-xl font-bold text-[var(--color-text-title)]">
              Why This Property Matches Your Criteria
            </h2>
          </div>

          <ScoreBreakdownBars
            finalScore={rankedContext.final_score}
            matchPercentage={rankedContext.match_percentage}
            componentScores={rankedContext.component_scores}
            activeWeights={rankedContext.active_weights}
          />

          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/60 p-4">
              <p className="text-xs font-bold text-[var(--color-text-title)] uppercase">
                Positive Highlights
              </p>
              <ul className="space-y-2">
                {rankedContext.positive_reasons.map((reason, idx) => (
                  <li
                    key={idx}
                    className="flex items-start gap-2 text-xs leading-relaxed text-[var(--color-text-body)]"
                  >
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-forest-700 dark:text-emerald-400" />
                    <span>{reason}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div className="space-y-2 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/60 p-4">
              <p className="text-xs font-bold text-[var(--color-text-title)] uppercase">
                Considerations &amp; Cautions
              </p>
              {rankedContext.cautions.length > 0 || activeRelaxedFilters.length > 0 ? (
                <ul className="space-y-2">
                  {rankedContext.cautions.map((caution, idx) => (
                    <li
                      key={idx}
                      className="flex items-start gap-2 text-xs leading-relaxed text-amber-800 dark:text-amber-300"
                    >
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
                      <span>{caution}</span>
                    </li>
                  ))}
                  {activeRelaxedFilters.map((relaxed, idx) => (
                    <li
                      key={`relaxed-${idx}`}
                      className="flex items-start gap-2 text-xs leading-relaxed text-amber-800 dark:text-amber-300"
                    >
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-500" />
                      <span>
                        <strong>Relaxed Filter ({relaxed.constraint}):</strong>{" "}
                        {relaxed.reason ?? "Broadened automatically while keeping maximum budget fixed."}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-[var(--color-text-subtle)]">
                  No weak component flags or relaxed hard filters triggered for this property.
                </p>
              )}
            </div>
          </div>
        </section>
      )}

      {/* Lifestyle Profile & Nearby Facilities */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-7 lg:col-span-2">
          <h2 className="font-display text-2xl font-bold text-[var(--color-text-title)] sm:text-[28px]">
            Lifestyle &amp; Neighborhood Profile
          </h2>
          <p className="mt-3 text-[17px] leading-relaxed text-[var(--color-text-body)]">
            {prop.lifestyle_description}
          </p>
        </div>

        <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-7">
          <h2 className="font-display text-2xl font-bold text-[var(--color-text-title)] sm:text-[28px]">
            Nearby Facilities
          </h2>
          <div className="mt-4 flex flex-wrap gap-2.5">
            {prop.nearby_facilities.map((facility) => (
              <span
                key={facility}
                className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1.5 text-[15px] font-medium text-[var(--color-text-title)]"
              >
                {facility}
              </span>
            ))}
          </div>
        </div>
      </section>

      {/* Investment Insights for Buy properties */}
      {!isRent && <InvestmentInsightsPanel property={prop} />}
    </div>
  );
}
