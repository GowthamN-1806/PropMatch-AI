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
    queryFn: () => listCommunities(),
  });

  const allPropertiesQuery = useQuery({
    queryKey: ["all-portfolio-properties"],
    queryFn: () => fetchAllPortfolioProperties(),
  });

  const communityChart = useMemo(() => {
    const list = communitiesQuery.data?.communities ?? [];
    return {
      x: list.map((c) => c.community),
      y: list.map((c) => c.property_count),
    };
  }, [communitiesQuery.data]);

  const priceByCommunity = useMemo(() => {
    const items = (allPropertiesQuery.data ?? []).filter(
      (p) => p.price_aed != null && p.price_aed > 0,
    );
    const grouped = new Map<string, { sum: number; count: number }>();
    for (const prop of items) {
      const prev = grouped.get(prop.community) ?? { sum: 0, count: 0 };
      grouped.set(prop.community, {
        sum: prev.sum + (prop.price_aed ?? 0),
        count: prev.count + 1,
      });
    }
    const sorted = Array.from(grouped.entries()).sort((a, b) =>
      a[0].localeCompare(b[0]),
    );
    return {
      x: sorted.map(([comm]) => comm),
      y: sorted.map(([, val]) => (val.count > 0 ? Math.round(val.sum / val.count) : 0)),
    };
  }, [allPropertiesQuery.data]);

  const yieldValues = useMemo(() => {
    return (allPropertiesQuery.data ?? [])
      .map((p) => p.rental_yield)
      .filter((y): y is number => y !== null && y !== undefined);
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
        <p className="text-xs font-semibold tracking-[0.14em] text-forest-700 dark:text-gold-400 uppercase">
          Dataset Analytics (Live SQLite Inventory)
        </p>
        <h2 className="mt-1 font-display text-2xl font-bold text-[var(--color-text-title)]">
          Dubai Portfolio Distributions
        </h2>
        <p className="mt-1 text-xs text-[var(--color-text-subtle)] sm:text-sm">
          Interactive client-side Plotly charts exploring community density,
          average sales price, and rental yield across 300 properties.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-5 shadow-xs">
          <PlotlyChart
            data={[
              {
                type: "bar",
                x: communityChart.x,
                y: communityChart.y,
                marker: { color: "#103f36" },
              },
            ]}
            layout={{
              title: { text: "Properties by Community" },
              xaxis: { tickangle: -25 },
              yaxis: { title: { text: "Count" } },
            }}
          />
        </div>

        <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-5 shadow-xs">
          <PlotlyChart
            data={[
              {
                type: "bar",
                x: priceByCommunity.x,
                y: priceByCommunity.y,
                marker: { color: "#c65b32" },
              },
            ]}
            layout={{
              title: { text: "Average Asking Price (AED)" },
              xaxis: { tickangle: -25 },
              yaxis: { title: { text: "AED" } },
            }}
          />
        </div>
      </div>

      <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-5 shadow-xs">
        <PlotlyChart
          data={[
            {
              type: "histogram",
              x: yieldValues,
              nbinsx: 12,
              marker: { color: "#c9a96e" },
            },
          ]}
          layout={{
            title: { text: "Gross Rental Yield Distribution (%)" },
            xaxis: { title: { text: "Yield %" } },
            yaxis: { title: { text: "Property Count" } },
          }}
        />
        <div className="mt-3 flex items-start gap-2 text-xs text-[var(--color-text-subtle)]">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-gold-500" />
          <span>
            Yield calculations represent gross yield across Buy properties
            (estimated annual rent divided by purchase price). Total dataset contains{" "}
            {communitiesQuery.data?.total_properties ?? 300} properties across 10 Dubai communities.
          </span>
        </div>
      </div>
    </section>
  );
}
