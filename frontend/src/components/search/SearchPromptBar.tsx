import { type FormEvent } from "react";
import {
  Building,
  KeyRound,
  RotateCcw,
  Search,
} from "lucide-react";
import type {
  FurnishingStatus,
  LeaseDurationType,
  ListingPurpose,
  PaymentFrequency,
} from "../../types/property";
import { cn } from "../../utils/cn";

export const BUY_PROMPTS: readonly string[] = [
  "Quiet 2BHK apartment in Dubai Marina under AED 2.5M.",
  "Family villa in Arabian Ranches near parks.",
  "Investment property with high rental yield.",
  "Apartment close to metro with waterfront lifestyle.",
];

export const RENT_PROMPTS: readonly string[] = [
  "Furnished 1-bed in Downtown Dubai up to 120,000 AED annually.",
  "Studio in JVC under 6,000 AED monthly, flexible lease.",
  "3-bedroom villa in Arabian Ranches with quarterly cheques.",
  "Short-term furnished apartment in Dubai Marina near metro.",
];

export interface StructuredFiltersState {
  community: string;
  propertyType: string;
  bedrooms: string;
  bathrooms: string;
  // Buy
  minPrice: string;
  maxPrice: string;
  // Rent
  rentalPeriod: "monthly" | "annual";
  minRent: string;
  maxRent: string;
  leaseDuration: LeaseDurationType | "";
  furnishing: FurnishingStatus | "";
  paymentFrequency: PaymentFrequency | "";
}

interface SearchPromptBarProps {
  query: string;
  listingPurpose: ListingPurpose;
  onPurposeChange: (purpose: ListingPurpose) => void;
  onQueryChange: (value: string) => void;
  onSubmit: (queryToRun: string, purpose: ListingPurpose) => void;
  isLoading: boolean;
  filters?: StructuredFiltersState;
  onFiltersChange?: (filters: StructuredFiltersState) => void;
  onResetFilters?: () => void;
}

const COMMUNITIES = [
  "Dubai Marina",
  "Downtown Dubai",
  "Palm Jumeirah",
  "Arabian Ranches",
  "Jumeirah Village Circle (JVC)",
  "Business Bay",
  "Dubai Hills Estate",
  "Dubai Creek Harbour",
  "Dubai South",
  "Dubai Islands",
];

const PROPERTY_TYPES = ["Studio", "Apartment", "Townhouse", "Villa"];

export function SearchPromptBar({
  query,
  listingPurpose,
  onPurposeChange,
  onQueryChange,
  onSubmit,
  isLoading,
  filters,
  onFiltersChange,
  onResetFilters,
}: SearchPromptBarProps) {
  const isRent = listingPurpose === "rent";
  const examplePrompts = isRent ? RENT_PROMPTS : BUY_PROMPTS;

  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = query.trim();
    if (trimmed && !isLoading) {
      onSubmit(trimmed, listingPurpose);
    }
  };

  const handleFilterUpdate = <K extends keyof StructuredFiltersState>(
    key: K,
    val: StructuredFiltersState[K],
  ) => {
    if (filters && onFiltersChange) {
      onFiltersChange({
        ...filters,
        [key]: val,
      });
    }
  };

  return (
    <section className="w-full space-y-6 rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8 lg:p-10">
      {/* Editorial Search Heading & Buy/Rent Switcher */}
      <div className="flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div className="max-w-2xl space-y-2">
          <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-[48px] sm:leading-[1.12]">
            Search properties
          </h1>
          <p className="text-[17px] leading-relaxed text-[var(--color-text-body)]">
            {isRent
              ? "Find your dream home to rent in Dubai. Filter by monthly or annual rent, lease duration, furnishing, and payment schedule."
              : "Find your ideal Dubai property to purchase. Search naturally or refine by neighborhood, property type, bedrooms, and budget."}
          </p>
        </div>

        {/* Buy / Rent Purpose Selector */}
        <div
          role="tablist"
          aria-label="Search Purpose"
          className="inline-flex shrink-0 items-center self-start rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] p-1.5 md:self-auto"
        >
          <button
            type="button"
            role="tab"
            aria-selected={!isRent}
            onClick={() => onPurposeChange("buy")}
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-[15px] font-semibold transition-all",
              !isRent
                ? "bg-terracotta-500 text-white shadow-xs"
                : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
            )}
          >
            <Building className="h-4 w-4" />
            Buy Property
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={isRent}
            onClick={() => onPurposeChange("rent")}
            className={cn(
              "inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-[15px] font-semibold transition-all",
              isRent
                ? "bg-forest-800 text-white shadow-xs"
                : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
            )}
          >
            <KeyRound className="h-4 w-4" />
            Rent a Home
          </button>
        </div>
      </div>

      {/* Main Natural Language Search Row */}
      <form onSubmit={handleFormSubmit} className="space-y-5">
        <div className="flex flex-col gap-3 sm:flex-row">
          <label htmlFor="property-search-input" className="sr-only">
            Describe your ideal property
          </label>
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-4 h-5 w-5 -translate-y-1/2 text-[var(--color-text-subtle)]" />
            <input
              id="property-search-input"
              type="text"
              value={query}
              onChange={(e) => onQueryChange(e.target.value)}
              placeholder={
                isRent
                  ? "e.g., Furnished 1BHK in Downtown Dubai up to 12,000 AED/mo, annual lease..."
                  : "e.g., Quiet 2BHK apartment in Dubai Marina under AED 2.5M near metro..."
              }
              className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] py-3.5 pr-4 pl-12 text-[17px] text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-700 focus:ring-1 focus:ring-forest-700 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading || !query.trim()}
            className={cn(
              "inline-flex shrink-0 items-center justify-center gap-2 rounded-xl px-7 py-3.5 text-base font-semibold text-white transition-colors disabled:cursor-not-allowed disabled:opacity-50",
              isRent
                ? "bg-forest-800 hover:bg-forest-700"
                : "bg-terracotta-500 hover:bg-terracotta-600",
            )}
          >
            <Search className="h-4 w-4" />
            {isLoading ? "Searching..." : "Search Properties"}
          </button>
        </div>

        {/* Horizontal Structured Filter Panel */}
        {filters && (
          <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70 p-4 sm:p-5">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-sm font-semibold text-[var(--color-text-title)]">
                {isRent ? "Filter Rental Homes" : "Filter Properties for Sale"}
              </span>
              {onResetFilters && (
                <button
                  type="button"
                  onClick={onResetFilters}
                  className="inline-flex items-center gap-1.5 text-sm font-medium text-[var(--color-text-subtle)] hover:text-[var(--color-text-title)]"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset Filters
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-5">
              {/* Location */}
              <div>
                <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                  Location
                </label>
                <select
                  value={filters.community}
                  onChange={(e) => handleFilterUpdate("community", e.target.value)}
                  className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                >
                  <option value="">All Communities</option>
                  {COMMUNITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>

              {/* Property Type */}
              <div>
                <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                  Property Type
                </label>
                <select
                  value={filters.propertyType}
                  onChange={(e) => handleFilterUpdate("propertyType", e.target.value)}
                  className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                >
                  <option value="">All Types</option>
                  {PROPERTY_TYPES.map((t) => (
                    <option key={t} value={t}>
                      {t}
                    </option>
                  ))}
                </select>
              </div>

              {/* Bedrooms */}
              <div>
                <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                  Bedrooms
                </label>
                <select
                  value={filters.bedrooms}
                  onChange={(e) => handleFilterUpdate("bedrooms", e.target.value)}
                  className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                >
                  <option value="">Any Bedrooms</option>
                  <option value="0">Studio</option>
                  <option value="1">1 Bedroom</option>
                  <option value="2">2 Bedrooms</option>
                  <option value="3">3 Bedrooms</option>
                  <option value="4">4+ Bedrooms</option>
                </select>
              </div>

              {/* Bathrooms */}
              <div>
                <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                  Bathrooms
                </label>
                <select
                  value={filters.bathrooms}
                  onChange={(e) => handleFilterUpdate("bathrooms", e.target.value)}
                  className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                >
                  <option value="">Any Bathrooms</option>
                  <option value="1">1+ Bathroom</option>
                  <option value="2">2+ Bathrooms</option>
                  <option value="3">3+ Bathrooms</option>
                  <option value="4">4+ Bathrooms</option>
                </select>
              </div>

              {/* Budget */}
              {!isRent ? (
                <div>
                  <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                    Max Price (AED)
                  </label>
                  <input
                    type="number"
                    placeholder="e.g. 2500000"
                    value={filters.maxPrice}
                    onChange={(e) => handleFilterUpdate("maxPrice", e.target.value)}
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-700 focus:outline-none"
                  />
                </div>
              ) : (
                <div>
                  <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                    {filters.rentalPeriod === "monthly" ? "Max Monthly (AED)" : "Max Annual (AED)"}
                  </label>
                  <input
                    type="number"
                    placeholder={filters.rentalPeriod === "monthly" ? "e.g. 12000" : "e.g. 140000"}
                    value={filters.maxRent}
                    onChange={(e) => handleFilterUpdate("maxRent", e.target.value)}
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-700 focus:outline-none"
                  />
                </div>
              )}
            </div>

            {/* Rental-Only Secondary Row */}
            {isRent && (
              <div className="mt-3.5 grid grid-cols-1 gap-3.5 border-t border-[var(--color-border-card)] pt-3.5 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                    Billing Period
                  </label>
                  <div className="flex rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-1">
                    <button
                      type="button"
                      onClick={() => handleFilterUpdate("rentalPeriod", "monthly")}
                      className={cn(
                        "flex-1 rounded-lg py-1.5 text-sm font-semibold transition-all",
                        filters.rentalPeriod === "monthly"
                          ? "bg-forest-800 text-white shadow-xs"
                          : "text-[var(--color-text-body)]",
                      )}
                    >
                      Monthly
                    </button>
                    <button
                      type="button"
                      onClick={() => handleFilterUpdate("rentalPeriod", "annual")}
                      className={cn(
                        "flex-1 rounded-lg py-1.5 text-sm font-semibold transition-all",
                        filters.rentalPeriod === "annual"
                          ? "bg-forest-800 text-white shadow-xs"
                          : "text-[var(--color-text-body)]",
                      )}
                    >
                      Annual
                    </button>
                  </div>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                    Lease Duration
                  </label>
                  <select
                    value={filters.leaseDuration}
                    onChange={(e) =>
                      handleFilterUpdate("leaseDuration", e.target.value as LeaseDurationType | "")
                    }
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                  >
                    <option value="">Any Duration</option>
                    <option value="short_term">Short-Term (1–6 mos)</option>
                    <option value="long_term">Long-Term (12+ mos)</option>
                    <option value="flexible">Flexible</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                    Furnishing
                  </label>
                  <select
                    value={filters.furnishing}
                    onChange={(e) =>
                      handleFilterUpdate("furnishing", e.target.value as FurnishingStatus | "")
                    }
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                  >
                    <option value="">Any Furnishing</option>
                    <option value="furnished">Furnished</option>
                    <option value="semi_furnished">Semi-Furnished</option>
                    <option value="unfurnished">Unfurnished</option>
                  </select>
                </div>

                <div>
                  <label className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]">
                    Payment Frequency
                  </label>
                  <select
                    value={filters.paymentFrequency}
                    onChange={(e) =>
                      handleFilterUpdate("paymentFrequency", e.target.value as PaymentFrequency | "")
                    }
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                  >
                    <option value="">Any Schedule</option>
                    <option value="monthly">Monthly (12 Cheques)</option>
                    <option value="quarterly">Quarterly (4 Cheques)</option>
                    <option value="semi_annual">Semi-Annual (2 Cheques)</option>
                    <option value="annual">Annual (1 Cheque)</option>
                  </select>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Quick Inspiration Prompts */}
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className="text-sm font-medium text-[var(--color-text-subtle)]">
            Try searching:
          </span>
          {examplePrompts.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={isLoading}
              onClick={() => {
                onQueryChange(prompt);
                onSubmit(prompt, listingPurpose);
              }}
              className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1.5 text-left text-sm text-[var(--color-text-body)] transition-colors hover:border-forest-700/50 hover:text-[var(--color-text-title)] disabled:opacity-50"
            >
              {prompt}
            </button>
          ))}
        </div>
      </form>
    </section>
  );
}
