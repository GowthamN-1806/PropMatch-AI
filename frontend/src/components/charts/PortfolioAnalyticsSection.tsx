import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Info } from "lucide-react";
import { extractApiErrorMessage } from "../../services/apiClient";
import {
  fetchAllPortfolioProperties,
  listCommunities,
} from "../../services/propertyService";
import { ErrorAlert } from "../common/ErrorAlert";
import { PlotlyChart } from "./PlotlyChart";

export function PortfolioAnalyticsSection() {
  const communitiesQuery = useQuery({
    queryKey: ["communities"],
    queryFn: listCommunities,
  });

  const allPropertiesQuery = useQuery({
    queryKey: ["all-portfolio-properties"],
    queryFn: fetchAllPortfolioProperties,
  });

  const communityChart = useMemo(() => {
    const list = communitiesQuery.data?.communities ?? [];
    return {
      x: list.map((c) => c.community),
      y: list.map((c) => c.property_count),
    };
  }, [communitiesQuery.data]);

  const priceByCommunity = useMemo(() => {
    const items = allPropertiesQuery.data ?? [];
    const grouped = new Map<string, { sum: number; count: number }>();
    for (const prop of items) {
      const prev = grouped.get(prop.community) ?? { sum: 0, count: 0 };
      grouped.set(prop.community, {
        sum: prev.sum + prop.price_aed,
        count: prev.count + 1,
      });
    }
    const sorted = Array.from(grouped.entries()).sort((a, b) =>
      a[0].localeCompare(b[0]),
    );
    return {
      x: sorted.map(([comm]) => comm),
      y: sorted.map(([, val]) => Math.round(val.sum / val.count)),
    };
  }, [allPropertiesQuery.data]);

  const yieldValues = useMemo(() => {
    return (allPropertiesQuery.data ?? []).map((p) => p.rental_yield);
  }, [allPropertiesQuery.data]);

  if (communitiesQuery.isError || allPropertiesQuery.isError) {
    return (
      <ErrorAlert
        title="Unable to load portfolio dataset metrics"
        message={extractApiErrorMessage(
          communitiesQuery.error ?? allPropertiesQuery.error,
        )}
      />
    );
  }

  return (
    <section className="space-y-6">
      <div>
        <p className="text-xs font-semibold tracking-[0.14em] text-gold-400 uppercase">
          Dataset Analytics (Live SQLite Inventory)
        </p>
        <h2 className="mt-1 font-display text-2xl font-semibold text-warm-50">
          Synthetic Property Portfolio Overview
        </h2>
      </div>

      {communitiesQuery.isLoading || allPropertiesQuery.isLoading ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="h-80 animate-pulse rounded-2xl bg-navy-900" />
          <div className="h-80 animate-pulse rounded-2xl bg-navy-900" />
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-warm-200 bg-warm-50 p-5 text-ink-900">
            <h3 className="text-sm font-semibold text-ink-900">
              Property Distribution by Community (Total:{" "}
              {communitiesQuery.data?.total_properties ?? 0})
            </h3>
            <PlotlyChart
              data={[
                {
                  type: "bar",
                  x: communityChart.x,
                  y: communityChart.y,
                  marker: { color: "#2a7b76" },
                },
              ]}
              layout={{
                xaxis: { tickangle: -30, automargin: true },
                yaxis: { title: "Properties" },
              }}
            />
          </div>

          <div className="rounded-2xl border border-warm-200 bg-warm-50 p-5 text-ink-900">
            <h3 className="text-sm font-semibold text-ink-900">
              Average Synthetic Price (AED) by Community
            </h3>
            <PlotlyChart
              data={[
                {
                  type: "bar",
                  x: priceByCommunity.x,
                  y: priceByCommunity.y,
                  marker: { color: "#111b36" },
                },
              ]}
              layout={{
                xaxis: { tickangle: -30, automargin: true },
                yaxis: { title: "Avg Price (AED)" },
              }}
            />
          </div>

          <div className="rounded-2xl border border-warm-200 bg-warm-50 p-5 text-ink-900 lg:col-span-2">
            <h3 className="text-sm font-semibold text-ink-900">
              Gross Rental Yield Distribution (%) Across{" "}
              {yieldValues.length} Synthetic Properties
            </h3>
            <PlotlyChart
              data={[
                {
                  type: "histogram",
                  x: yieldValues,
                  nbinsx: 15,
                  marker: { color: "#c9a96e" },
                },
              ]}
              layout={{
                xaxis: { title: "Gross Rental Yield (%)" },
                yaxis: { title: "Property Count" },
              }}
            />
          </div>
        </div>
      )}

      <div className="flex items-start gap-3 rounded-2xl border border-navy-800 bg-navy-900/80 p-5 text-xs leading-relaxed text-warm-200/80">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-gold-400" />
        <div>
          <p className="font-semibold text-warm-50">
            Backend Telemetry Scope Notice
          </p>
          <p className="mt-1">
            Charts above are computed directly from live{" "}
            <code className="font-mono text-gold-400">GET /api/communities</code>{" "}
            and{" "}
            <code className="font-mono text-gold-400">GET /api/properties</code>{" "}
            responses. Aggregate Search Activity, Search History, and Feedback
            Distribution endpoints are not exposed by the backend yet, so those
            metrics are intentionally omitted rather than fabricated.
          </p>
        </div>
      </div>
    </section>
  );
}
