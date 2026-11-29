import { Building2, Home, Landmark } from "lucide-react";
import { cn } from "../../utils/cn";

interface PropertyPlaceholderProps {
  propertyType: string;
  community: string;
  className?: string;
}

export function PropertyPlaceholder({
  propertyType,
  community,
  className,
}: PropertyPlaceholderProps) {
  const Icon =
    propertyType === "Villa"
      ? Home
      : propertyType === "Townhouse"
        ? Landmark
        : Building2;

  return (
    <div
      className={cn(
        "relative flex flex-col justify-between overflow-hidden rounded-xl border border-navy-800/20 bg-navy-900 p-4 text-warm-50",
        className,
      )}
    >
      <svg
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 h-full w-full opacity-15"
        viewBox="0 0 320 140"
        fill="none"
      >
        <path
          d="M0 110 H320 M0 70 H320 M60 0 V140 M160 0 V140 M260 0 V140"
          stroke="#c9a96e"
          strokeWidth="0.75"
          strokeDasharray="3 4"
        />
        <rect
          x="190"
          y="26"
          width="88"
          height="84"
          stroke="#34918b"
          strokeWidth="1"
        />
      </svg>

      <div className="relative flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 rounded-md border border-gold-500/35 bg-navy-950/75 px-2.5 py-1 text-[11px] font-medium text-gold-400">
          <Icon className="h-3.5 w-3.5" />
          {propertyType}
        </span>
      </div>

      <div className="relative mt-6">
        <p className="text-xs font-medium text-warm-200/80">{community}</p>
        <p className="mt-0.5 text-[11px] text-warm-200/50">
          No external listing photo (synthetic property record)
        </p>
      </div>
    </div>
  );
}
