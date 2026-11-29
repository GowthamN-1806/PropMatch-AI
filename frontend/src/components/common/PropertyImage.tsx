import { useEffect, useState } from "react";
import { Building2, Home, Landmark, Sparkles } from "lucide-react";
import type { ListingPurpose } from "../../types/property";
import { cn } from "../../utils/cn";
import { resolvePropertyImage } from "../../utils/propertyImages";

interface PropertyImageProps {
  src?: string | null;
  propertyId?: string;
  alt: string;
  propertyType: string;
  community: string;
  listingPurpose?: ListingPurpose;
  matchPercentage?: number | null;
  className?: string;
  imageClassName?: string;
}

export function PropertyImage({
  src,
  propertyId,
  alt,
  propertyType,
  community,
  listingPurpose = "buy",
  matchPercentage,
  className,
  imageClassName,
}: PropertyImageProps) {
  const fallbackLocal = resolvePropertyImage(null, propertyType, propertyId ?? community);
  const initialSrc = resolvePropertyImage(src, propertyType, propertyId ?? community);

  const [currentSrc, setCurrentSrc] = useState(initialSrc);
  const [isLoaded, setIsLoaded] = useState(false);
  const [hasFatalError, setHasFatalError] = useState(false);

  useEffect(() => {
    setCurrentSrc(resolvePropertyImage(src, propertyType, propertyId ?? community));
    setIsLoaded(false);
    setHasFatalError(false);
  }, [src, propertyType, propertyId, community]);

  const Icon =
    propertyType === "Villa"
      ? Home
      : propertyType === "Townhouse"
        ? Landmark
        : Building2;

  const isRent = listingPurpose === "rent";

  const handleImageError = () => {
    if (currentSrc !== fallbackLocal) {
      setCurrentSrc(fallbackLocal);
    } else {
      setHasFatalError(true);
    }
  };

  return (
    <div
      className={cn(
        "relative w-full overflow-hidden rounded-xl bg-charcoal-900 text-warm-50",
        className ?? "h-56",
      )}
    >
      {!hasFatalError ? (
        <>
          {!isLoaded && (
            <div className="absolute inset-0 animate-pulse bg-charcoal-800" />
          )}
          <img
            src={currentSrc}
            alt={alt}
            loading="lazy"
            onLoad={() => setIsLoaded(true)}
            onError={handleImageError}
            className={cn(
              "h-full w-full object-cover transition-all duration-300",
              isLoaded ? "opacity-100 scale-100" : "opacity-0 scale-105",
              imageClassName,
            )}
          />
          <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-charcoal-950/55 via-transparent to-charcoal-950/35" />
          <span className="absolute bottom-2.5 left-3 z-10 rounded-md bg-charcoal-950/65 px-2 py-0.5 text-[11px] font-medium text-warm-100/90 backdrop-blur-xs">
            Illustrative image
          </span>
        </>
      ) : (
        <div className="relative flex h-full w-full flex-col justify-between bg-gradient-to-br from-charcoal-900 via-charcoal-850 to-forest-900 p-4 text-warm-50">
          <div />
          <div className="relative z-10">
            <p className="font-display text-sm font-semibold tracking-wide text-warm-100">
              {community}
            </p>
            <p className="text-xs text-muted-light">
              Illustrative {propertyType.toLowerCase()} listing
            </p>
          </div>
        </div>
      )}

      {/* Floating Badges */}
      <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-1.5">
        <span
          className={cn(
            "rounded-lg px-2.5 py-1 text-xs font-semibold tracking-wide shadow-sm",
            isRent
              ? "border border-forest-600/40 bg-forest-800 text-warm-50"
              : "border border-terracotta-400/40 bg-terracotta-500 text-warm-50",
          )}
        >
          {isRent ? "For Rent" : "For Sale"}
        </span>

        <span className="inline-flex items-center gap-1 rounded-lg border border-gold-500/35 bg-charcoal-950/80 px-2.5 py-1 text-xs font-medium text-gold-400 backdrop-blur-xs">
          <Icon className="h-3.5 w-3.5" />
          {propertyType}
        </span>
      </div>

      {matchPercentage != null && (
        <span className="absolute top-3 right-3 z-10 inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-900/90 px-2.5 py-1 text-xs font-semibold text-emerald-100 shadow-sm backdrop-blur-xs">
          <Sparkles className="h-3.5 w-3.5 text-emerald-300" />
          {Math.round(matchPercentage)}% Match
        </span>
      )}
    </div>
  );
}
