import { cn } from "../../utils/cn";

interface ScoreBreakdownBarsProps {
  finalScore: number;
  matchPercentage: number;
  componentScores: Record<string, number>;
  activeWeights: Record<string, number>;
}

const COMPONENT_ORDER: Array<{ key: string; label: string }> = [
  { key: "semantic", label: "Semantic Fit" },
  { key: "budget", label: "Budget Fit" },
  { key: "metro", label: "Metro Access" },
  { key: "yield", label: "Rental Yield" },
  { key: "lifestyle", label: "Lifestyle Match" },
  { key: "personalization", label: "Personalization" },
];

export function ScoreBreakdownBars({
  finalScore,
  matchPercentage,
  componentScores,
  activeWeights,
}: ScoreBreakdownBarsProps) {
  const activeEntries = COMPONENT_ORDER.filter(
    ({ key }) => componentScores[key] !== undefined,
  );

  return (
    <div className="rounded-xl border border-warm-200 bg-warm-100/75 p-4">
      <div className="flex items-center justify-between gap-2 border-b border-warm-200 pb-2.5">
        <span className="text-xs font-semibold tracking-wide text-ink-600 uppercase">
          Match Score Breakdown
        </span>
        <span className="font-mono text-xs font-semibold text-teal-700">
          {matchPercentage.toFixed(1)}% ({finalScore.toFixed(4)})
        </span>
      </div>

      <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
        {activeEntries.map(({ key, label }) => {
          const score = componentScores[key] ?? 0;
          const weight = activeWeights[key];
          const pct = Math.max(0, Math.min(100, Math.round(score * 100)));

          return (
            <div key={key} className="space-y-1">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-medium text-ink-900">
                  {label}
                  {weight !== undefined && (
                    <span className="ml-1 text-ink-400">
                      ({Math.round(weight * 100)}% wt)
                    </span>
                  )}
                </span>
                <span className="font-mono font-medium text-ink-700">
                  {pct}%
                </span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-warm-200">
                <div
                  className={cn(
                    "h-full rounded-full transition-all duration-300",
                    key === "personalization"
                      ? "bg-gold-500"
                      : pct >= 75
                        ? "bg-teal-600"
                        : pct >= 50
                          ? "bg-navy-800"
                          : "bg-amber-600",
                  )}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
