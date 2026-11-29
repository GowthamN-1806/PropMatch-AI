import { Info } from "lucide-react";
import type { Property } from "../../types/property";
import {
  computeIllustrativeNetYield,
  formatAed,
  formatAedExact,
  formatPercent,
  formatPricePerSqft,
} from "../../utils/formatters";

interface InvestmentInsightsPanelProps {
  property: Property;
}

export function InvestmentInsightsPanel({
  property,
}: InvestmentInsightsPanelProps) {
  const { netAnnualRent, netYieldPct } = computeIllustrativeNetYield(property);

  return (
    <section className="rounded-2xl border border-warm-200 bg-warm-50 p-6 text-ink-900 shadow-sm sm:p-7">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-warm-200 pb-4">
        <div>
          <p className="text-xs font-semibold tracking-[0.14em] text-teal-700 uppercase">
            Investment Insights
          </p>
          <h2 className="mt-1 font-display text-xl font-semibold text-ink-900">
            Synthetic Cash-Flow &amp; Yield Summary
          </h2>
        </div>
        <span className="rounded-full border border-navy-800/15 bg-warm-100 px-3 py-1 text-xs font-medium text-ink-700">
          {property.investment_category}
        </span>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <div className="rounded-xl border border-warm-200 bg-white p-4">
          <p className="text-[11px] font-medium text-ink-400 uppercase">
            Purchase Price
          </p>
          <p className="mt-1.5 text-base font-semibold text-ink-900">
            {formatAed(property.price_aed)}
          </p>
          <p className="mt-1 text-[11px] text-ink-500">
            {formatPricePerSqft(property.price_aed, property.size_sqft)}
          </p>
        </div>

        <div className="rounded-xl border border-warm-200 bg-white p-4">
          <p className="text-[11px] font-medium text-ink-400 uppercase">
            Est. Annual Rent
          </p>
          <p className="mt-1.5 text-base font-semibold text-ink-900">
            {formatAed(property.estimated_annual_rent)}
          </p>
          <p className="mt-1 text-[11px] text-ink-500">Gross synthetic rent</p>
        </div>

        <div className="rounded-xl border border-warm-200 bg-white p-4">
          <p className="text-[11px] font-medium text-ink-400 uppercase">
            Gross Rental Yield
          </p>
          <p className="mt-1.5 font-mono text-base font-semibold text-teal-700">
            {formatPercent(property.rental_yield)}
          </p>
          <p className="mt-1 text-[11px] text-ink-500">Before service charges</p>
        </div>

        <div className="rounded-xl border border-warm-200 bg-white p-4">
          <p className="text-[11px] font-medium text-ink-400 uppercase">
            Annual Service Charge
          </p>
          <p className="mt-1.5 text-base font-semibold text-ink-900">
            {formatAedExact(property.service_charge)}
          </p>
          <p className="mt-1 text-[11px] text-ink-500">Illustrative upkeep</p>
        </div>

        <div className="rounded-xl border border-teal-600/25 bg-teal-600/5 p-4">
          <p className="text-[11px] font-medium text-teal-700 uppercase">
            Illustrative Net Yield
          </p>
          <p className="mt-1.5 font-mono text-base font-semibold text-teal-700">
            {formatPercent(netYieldPct)}
          </p>
          <p className="mt-1 text-[11px] text-ink-600">
            Net rent: {formatAed(netAnnualRent)}/yr
          </p>
        </div>
      </div>

      <div className="mt-4 flex items-start gap-2.5 rounded-xl border border-warm-200 bg-warm-100/80 px-4 py-3 text-xs leading-relaxed text-ink-600">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-gold-500" />
        <span>
          Illustrative calculation derived solely from backend synthetic values:
          net annual rent = estimated annual rent minus annual service charge.
          Does not account for financing, vacancy, taxes, or transaction fees,
          and does not constitute financial or investment advice.
        </span>
      </div>
    </section>
  );
}
