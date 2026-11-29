import { useState, type FormEvent } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, Building, KeyRound, MapPin, Search, Sparkles } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ErrorAlert } from "../components/common/ErrorAlert";
import { LoadingSkeleton } from "../components/common/LoadingSkeleton";
import { CatalogPropertyCard } from "../components/properties/CatalogPropertyCard";
import { useSession } from "../context/SessionContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { listProperties } from "../services/propertyService";
import { runHybridSearch } from "../services/searchService";
import type { ListingPurpose } from "../types/property";
import type { HybridSearchResponse } from "../types/search";
import { cn } from "../utils/cn";

const HERO_IMAGE =
  "https://images.unsplash.com/photo-1613490493576-7fde63acd811?auto=format&fit=crop&w=1600&q=85";

const COMMUNITIES = [
  "Dubai Marina",
  "Downtown Dubai",
  "Palm Jumeirah",
  "Arabian Ranches",
  "Jumeirah Village Circle (JVC)",
  "Business Bay",
  "Dubai Hills Estate",
  "Dubai Creek Harbour",
];

const PROPERTY_TYPES = ["Studio", "Apartment", "Townhouse", "Villa"];

export function HomePage() {
  const navigate = useNavigate();
  const { userId, activePurpose, setActivePurpose, setLatestSearch } = useSession();

  const [purpose, setPurpose] = useState<ListingPurpose>(activePurpose);
  const [locationInput, setLocationInput] = useState("");
  const [propertyType, setPropertyType] = useState("");
  const [maxBudget, setMaxBudget] = useState("");

  const isRent = purpose === "rent";

  const featuredQuery = useQuery({
    queryKey: ["home-featured", purpose],
    queryFn: () =>
      listProperties({
        page: 1,
        page_size: 8,
        listing_purpose: purpose,
      }),
  });

  const searchMutation = useMutation<HybridSearchResponse, unknown, string>({
    mutationFn: (queryText: string) =>
      runHybridSearch({
        query: queryText,
        listing_purpose: purpose,
        user_id: userId,
        top_k: 12,
      }),
    onSuccess: (response) => {
      setActivePurpose(purpose);
      setLatestSearch(response);
      navigate(`/search?purpose=${purpose}`);
    },
  });

  const handlePurposeSwitch = (next: ListingPurpose) => {
    setPurpose(next);
    setActivePurpose(next);
  };

  const handleHeroSearch = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const parts: string[] = [];
    parts.push(isRent ? "Rent" : "Buy");
    if (propertyType) {
      parts.push(propertyType.toLowerCase());
    } else {
      parts.push("property");
    }
    if (locationInput) {
      parts.push(`in ${locationInput}`);
    } else {
      parts.push("in Dubai");
    }
    if (maxBudget.trim()) {
      parts.push(
        isRent
          ? `under AED ${maxBudget.trim()} per month`
          : `under AED ${maxBudget.trim()}`,
      );
    }
    searchMutation.mutate(parts.join(" "));
  };

  return (
    <div className="space-y-14">
      {/* Editorial Hero Section */}
      <section className="relative overflow-hidden rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] shadow-sm">
        <div className="grid items-center gap-8 lg:grid-cols-12">
          {/* Left Copy & Integrated Search */}
          <div className="space-y-6 p-6 sm:p-10 lg:col-span-7 lg:py-14 lg:pl-12">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/35 bg-gold-500/10 px-3.5 py-1.5 text-sm font-medium text-gold-600 dark:text-gold-400">
              <Sparkles className="h-4 w-4 text-gold-500" />
              Curated Dubai Real Estate
            </div>

            <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-5xl lg:text-[62px] lg:leading-[1.08]">
              Find a place that feels like home.
            </h1>

            <p className="max-w-xl text-[17px] leading-relaxed text-[var(--color-text-body)] sm:text-lg">
              Explore thoughtfully selected apartments, townhouses, and private
              villas across Dubai&apos;s premier neighborhoods — tailored to
              your budget and lifestyle for buying or renting.
            </p>

            {/* Integrated Horizontal Property Search */}
            <form
              onSubmit={handleHeroSearch}
              className="space-y-4 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] p-4 shadow-xs sm:p-5"
            >
              {/* Buy / Rent Selector */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div
                  role="tablist"
                  aria-label="Home Search Purpose"
                  className="inline-flex rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-1"
                >
                  <button
                    type="button"
                    role="tab"
                    aria-selected={!isRent}
                    onClick={() => handlePurposeSwitch("buy")}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-all",
                      !isRent
                        ? "bg-terracotta-500 text-white shadow-xs"
                        : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
                    )}
                  >
                    <Building className="h-4 w-4" />
                    Buy
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={isRent}
                    onClick={() => handlePurposeSwitch("rent")}
                    className={cn(
                      "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold transition-all",
                      isRent
                        ? "bg-forest-800 text-white shadow-xs"
                        : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
                    )}
                  >
                    <KeyRound className="h-4 w-4" />
                    Rent
                  </button>
                </div>

                <Link
                  to={`/search?purpose=${purpose}`}
                  className="inline-flex items-center gap-1 text-sm font-semibold text-forest-800 hover:underline dark:text-gold-400"
                >
                  Advanced AI Search
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </div>

              {/* Controls Grid */}
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label
                    htmlFor="hero-location"
                    className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]"
                  >
                    Location
                  </label>
                  <div className="relative">
                    <MapPin className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[var(--color-text-subtle)]" />
                    <select
                      id="hero-location"
                      value={locationInput}
                      onChange={(e) => setLocationInput(e.target.value)}
                      className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] py-2.5 pr-3 pl-9 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                    >
                      <option value="">All Dubai</option>
                      {COMMUNITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="hero-type"
                    className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]"
                  >
                    Property Type
                  </label>
                  <select
                    id="hero-type"
                    value={propertyType}
                    onChange={(e) => setPropertyType(e.target.value)}
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] focus:border-forest-700 focus:outline-none"
                  >
                    <option value="">Any Type</option>
                    {PROPERTY_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="hero-budget"
                    className="mb-1 block text-sm font-medium text-[var(--color-text-subtle)]"
                  >
                    {isRent ? "Max Monthly (AED)" : "Max Budget (AED)"}
                  </label>
                  <input
                    id="hero-budget"
                    type="number"
                    value={maxBudget}
                    onChange={(e) => setMaxBudget(e.target.value)}
                    placeholder={isRent ? "e.g. 12000" : "e.g. 2500000"}
                    className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-2.5 text-[15px] text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-700 focus:outline-none"
                  />
                </div>

                <div className="flex items-end">
                  <button
                    type="submit"
                    disabled={searchMutation.isPending}
                    className={cn(
                      "inline-flex w-full items-center justify-center gap-2 rounded-xl px-5 py-2.5 text-base font-semibold text-white transition-colors disabled:opacity-60",
                      isRent
                        ? "bg-forest-800 hover:bg-forest-700"
                        : "bg-terracotta-500 hover:bg-terracotta-600",
                    )}
                  >
                    <Search className="h-4 w-4" />
                    {searchMutation.isPending ? "Searching..." : "Search"}
                  </button>
                </div>
              </div>
            </form>
          </div>

          {/* Right Hero Property Image */}
          <div className="relative h-72 w-full sm:h-96 lg:col-span-5 lg:h-full lg:min-h-[540px]">
            <img
              src={HERO_IMAGE}
              alt="Luxury waterfront villa in Dubai"
              className="h-full w-full object-cover"
            />
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-charcoal-950/50 via-transparent to-transparent lg:bg-gradient-to-r lg:from-[var(--color-bg-card)]/30 lg:via-transparent" />
            <div className="absolute right-5 bottom-5 left-5 rounded-2xl border border-white/20 bg-charcoal-950/75 p-4 text-white backdrop-blur-md">
              <p className="font-display text-lg font-semibold">
                Palm Jumeirah · Waterfront Collection
              </p>
              <p className="mt-0.5 text-sm text-warm-100/85">
                300 verified Dubai Buy &amp; Rent properties across 10 premier communities.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Featured Dubai Properties Below the Hero */}
      <section className="space-y-6">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-1.5">
            <h2 className="font-display text-3xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-[34px]">
              {isRent ? "Featured Homes for Rent" : "Featured Properties for Sale"}
            </h2>
            <p className="text-[17px] text-[var(--color-text-body)]">
              Handpicked residences across Dubai Marina, Downtown Dubai, Palm
              Jumeirah, and Arabian Ranches.
            </p>
          </div>

          <Link
            to={`/search?purpose=${purpose}`}
            className="inline-flex items-center gap-2 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-5 py-2.5 text-[15px] font-semibold text-[var(--color-text-title)] transition-colors hover:bg-[var(--color-border-card)]/40"
          >
            Browse All {isRent ? "Rentals" : "Properties"}
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        {featuredQuery.isError && (
          <ErrorAlert
            title="Unable to load featured properties"
            message={extractApiErrorMessage(featuredQuery.error)}
            onRetry={() => void featuredQuery.refetch()}
          />
        )}

        {featuredQuery.isLoading ? (
          <LoadingSkeleton count={4} />
        ) : (
          <div className="grid w-full gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
            {(featuredQuery.data?.items ?? []).map((prop) => (
              <CatalogPropertyCard key={prop.id} property={prop} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
