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
  const netAnnualRent = property.estimated_annual_rent - property.service_charge;
  const netYieldPct =
    property.price_aed > 0 ? (netAnnualRent / property.price_aed) * 100 : 0;
  return {
    netAnnualRent,
    netYieldPct,
  };
}
