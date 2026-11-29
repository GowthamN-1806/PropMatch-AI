import { Award, Check } from "lucide-react";
import { Link } from "react-router-dom";
import type { PropertyCompareResponse } from "../../types/comparison";
import {
  formatAed,
  formatBedrooms,
  formatMetroDistance,
  formatPercent,
  formatSqft,
} from "../../utils/formatters";
import { cn } from "../../utils/cn";

interface ComparisonMatrixProps {
  comparison: PropertyCompareResponse;
}

function WinnerTag({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-teal-600/30 bg-teal-600/15 px-2 py-0.5 text-[10px] font-semibold text-teal-700">
      <Award className="h-3 w-3" />
      {label}
    </span>
  );
}

export function ComparisonMatrix({ comparison }: ComparisonMatrixProps) {
  const { properties, winners, verdict } = comparison;

  const isWinner = (list: string[], id: string) => list.includes(id);

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-teal-500/30 bg-navy-900 p-5 text-warm-50">
        <p className="text-xs font-semibold tracking-[0.14em] text-gold-400 uppercase">
          Comparison Verdict
        </p>
        <p className="mt-2 text-sm leading-relaxed text-warm-100">{verdict}</p>
      </div>

      <div className="overflow-x-auto rounded-2xl border border-warm-200 bg-warm-50 text-ink-900 shadow-sm">
        <table className="w-full min-w-[680px] border-collapse text-left text-sm">
          <thead>
            <tr className="border-b border-warm-200 bg-warm-100/80">
              <th className="w-44 px-5 py-4 text-xs font-semibold tracking-wide text-ink-600 uppercase">
                Attribute
              </th>
              {properties.map((prop) => (
                <th key={prop.id} className="px-5 py-4 align-top">
                  <Link
                    to={`/properties/${encodeURIComponent(prop.id)}`}
                    className="font-display text-base font-semibold text-ink-900 hover:text-teal-700"
                  >
                    {prop.title}
                  </Link>
                  <p className="mt-0.5 text-xs font-normal text-ink-500">
                    {prop.community} · {prop.property_type}
                  </p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {isWinner(winners.best_value, prop.id) && (
                      <WinnerTag label="Best Value" />
                    )}
                    {isWinner(winners.best_yield, prop.id) && (
                      <WinnerTag label="Best Yield" />
                    )}
                    {isWinner(winners.closest_to_metro, prop.id) && (
                      <WinnerTag label="Closest to Metro" />
                    )}
                    {isWinner(winners.quietest, prop.id) && (
                      <WinnerTag label="Quietest" />
                    )}
                  </div>
                </th>
              ))}
            </tr>
          </thead>

          <tbody className="divide-y divide-warm-200">
            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Price
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-5 py-3.5 font-semibold text-ink-900">
                  {formatAed(prop.price_aed)}
                </td>
              ))}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Price / Sq Ft
              </td>
              {properties.map((prop) => {
                const win = isWinner(winners.best_value, prop.id);
                return (
                  <td
                    key={prop.id}
                    className={cn(
                      "px-5 py-3.5 font-mono text-xs",
                      win ? "font-semibold text-teal-700" : "text-ink-900",
                    )}
                  >
                    {prop.price_per_sqft !== null
                      ? `AED ${prop.price_per_sqft.toLocaleString("en-US", { maximumFractionDigits: 2 })}`
                      : "—"}
                    {win && <Check className="ml-1.5 inline h-3.5 w-3.5" />}
                  </td>
                );
              })}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Bedrooms
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-5 py-3.5 text-ink-900">
                  {formatBedrooms(prop.bedrooms)}
                </td>
              ))}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Size
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-5 py-3.5 text-ink-900">
                  {formatSqft(prop.size_sqft)}
                </td>
              ))}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Metro Distance
              </td>
              {properties.map((prop) => {
                const win = isWinner(winners.closest_to_metro, prop.id);
                return (
                  <td
                    key={prop.id}
                    className={cn(
                      "px-5 py-3.5",
                      win ? "font-semibold text-teal-700" : "text-ink-900",
                    )}
                  >
                    {formatMetroDistance(prop.metro_distance_m)}
                    {win && <Check className="ml-1.5 inline h-3.5 w-3.5" />}
                  </td>
                );
              })}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Gross Rental Yield
              </td>
              {properties.map((prop) => {
                const win = isWinner(winners.best_yield, prop.id);
                return (
                  <td
                    key={prop.id}
                    className={cn(
                      "px-5 py-3.5 font-mono text-xs",
                      win ? "font-semibold text-teal-700" : "text-ink-900",
                    )}
                  >
                    {formatPercent(prop.rental_yield)}
                    {win && <Check className="ml-1.5 inline h-3.5 w-3.5" />}
                  </td>
                );
              })}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Est. Annual Rent
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-5 py-3.5 text-ink-900">
                  {formatAed(prop.estimated_annual_rent)}
                </td>
              ))}
            </tr>

            <tr>
              <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                Noise Level
              </td>
              {properties.map((prop) => {
                const win = isWinner(winners.quietest, prop.id);
                return (
                  <td
                    key={prop.id}
                    className={cn(
                      "px-5 py-3.5",
                      win ? "font-semibold text-teal-700" : "text-ink-900",
                    )}
                  >
                    {prop.noise_level ?? "—"}
                    {win && <Check className="ml-1.5 inline h-3.5 w-3.5" />}
                  </td>
                );
              })}
            </tr>

            {properties.some((p) => p.recommendation_score !== null) && (
              <tr>
                <td className="px-5 py-3.5 text-xs font-semibold text-ink-600 uppercase">
                  Match Score
                </td>
                {properties.map((prop) => (
                  <td
                    key={prop.id}
                    className="px-5 py-3.5 font-mono text-xs font-semibold text-navy-900"
                  >
                    {prop.recommendation_score !== null
                      ? `${(prop.recommendation_score * 100).toFixed(1)}%`
                      : "—"}
                  </td>
                ))}
              </tr>
            )}

            <tr>
              <td className="px-5 py-3.5 align-top text-xs font-semibold text-ink-600 uppercase">
                Nearby Facilities
              </td>
              {properties.map((prop) => (
                <td key={prop.id} className="px-5 py-3.5 align-top">
                  <div className="flex flex-wrap gap-1.5">
                    {prop.nearby_facilities.map((facility) => (
                      <span
                        key={facility}
                        className="rounded-md border border-warm-200 bg-white px-2 py-0.5 text-[11px] text-ink-700"
                      >
                        {facility}
                      </span>
                    ))}
                  </div>
                </td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
