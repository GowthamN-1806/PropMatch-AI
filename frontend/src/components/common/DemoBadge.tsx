import { cn } from "../../utils/cn";

interface DemoBadgeProps {
  className?: string;
  label?: string;
}

export function DemoBadge({
  className,
  label = "Synthetic Demo Listing",
}: DemoBadgeProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border border-gold-500/35 bg-gold-500/10 px-2.5 py-0.5 text-[11px] font-medium tracking-wide text-gold-500",
        className,
      )}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-gold-500" />
      {label}
    </span>
  );
}
