import { useEffect, useRef } from "react";
import Plotly from "plotly.js-dist-min";

interface PlotlyChartProps {
  data: Array<Record<string, unknown>>;
  layout: Record<string, unknown>;
  className?: string;
}

export function PlotlyChart({ data, layout, className }: PlotlyChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const node = containerRef.current;
    if (!node) {
      return;
    }

    void Plotly.newPlot(
      node,
      data,
      {
        paper_bgcolor: "rgba(0,0,0,0)",
        plot_bgcolor: "rgba(0,0,0,0)",
        font: {
          family: "Inter, system-ui, sans-serif",
          color: "#151c2c",
          size: 11,
        },
        margin: { t: 28, r: 16, b: 64, l: 56 },
        ...layout,
      },
      {
        responsive: true,
        displayModeBar: false,
      },
    );

    return () => {
      Plotly.purge(node);
    };
  }, [data, layout]);

  return <div ref={containerRef} className={className ?? "h-72 w-full"} />;
}
