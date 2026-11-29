import type { Property } from "../types/property";

export function formatAed(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  return `AED ${Math.round(amount).toLocaleString("en-US")}`;
}

export function formatAedExact(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  return `AED ${amount.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export function formatMonthlyRent(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  return `AED ${Math.round(amount).toLocaleString("en-US")}/mo`;
}

export function formatAnnualRent(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) {
    return "—";
  }
  return `AED ${Math.round(amount).toLocaleString("en-US")}/yr`;
}

export function formatPropertyPriceOrRent(property: Property): string {
  if (property.listing_purpose === "rent") {
    if (property.monthly_rent != null && property.monthly_rent > 0) {
      return formatMonthlyRent(property.monthly_rent);
    }
    if (property.annual_rent != null && property.annual_rent > 0) {
      return formatAnnualRent(property.annual_rent);
    }
  }
  return formatAed(property.price_aed);
}

export function formatLeaseDuration(
  duration: string | null | undefined,
): string {
  if (!duration) return "Flexible";
  switch (duration) {
    case "short_term":
      return "Short-Term (1–6 mos)";
    case "long_term":
      return "Long-Term (12+ mos)";
    case "flexible":
      return "Flexible Lease";
    default:
      return duration.replace("_", " ");
  }
}

export function formatFurnishing(status: string | null | undefined): string {
  if (!status) return "Unspecified";
  switch (status) {
    case "furnished":
      return "Furnished";
    case "semi_furnished":
      return "Semi-Furnished";
    case "unfurnished":
      return "Unfurnished";
    default:
      return status.replace("_", " ");
  }
}

export function formatPaymentFrequency(
  frequency: string | null | undefined,
): string {
  if (!frequency) return "Flexible";
  switch (frequency) {
    case "monthly":
      return "Monthly (12 Cheques)";
    case "quarterly":
      return "Quarterly (4 Cheques)";
    case "semi_annual":
      return "Semi-Annual (2 Cheques)";
    case "annual":
      return "Annual (1 Cheque)";
    default:
      return frequency.replace("_", " ");
  }
}

export function formatSqft(sqft: number | null | undefined): string {
  if (sqft === null || sqft === undefined || Number.isNaN(sqft)) {
    return "—";
  }
  return `${sqft.toLocaleString("en-US")} sq ft`;
}

export function formatMetroDistance(meters: number | null | undefined): string {
  if (meters === null || meters === undefined || Number.isNaN(meters)) {
    return "—";
  }
  if (meters >= 1000) {
    return `${(meters / 1000).toFixed(1)} km`;
  }
  return `${Math.round(meters).toLocaleString("en-US")} m`;
}

export function formatPercent(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(digits)}%`;
}

export function formatBedrooms(bedrooms: number | null | undefined): string {
  if (bedrooms === null || bedrooms === undefined) {
    return "—";
  }
  return bedrooms === 0 ? "Studio" : `${bedrooms} BR`;
}

export function formatPricePerSqft(
  priceAed: number | null | undefined,
  sizeSqft: number | null | undefined,
): string {
  if (!priceAed || !sizeSqft || sizeSqft <= 0) {
    return "—";
  }
  const ppsf = priceAed / sizeSqft;
  return `AED ${ppsf.toLocaleString("en-US", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  })}/sq ft`;
}

export function computeIllustrativeNetYield(property: Property): {
  netAnnualRent: number;
  netYieldPct: number;
} {
  const annualRent = property.estimated_annual_rent ?? property.annual_rent ?? 0;
  const serviceCharge = property.service_charge ?? 0;
  const netAnnualRent = Math.max(0, annualRent - serviceCharge);
  const price = property.price_aed ?? 0;
  const netYieldPct = price > 0 ? (netAnnualRent / price) * 100 : 0;
  return {
    netAnnualRent,
    netYieldPct,
  };
}
