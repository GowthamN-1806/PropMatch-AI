import { cn } from "../utils/cn";

interface StatusBadgeProps {
  isLoading: boolean;
  isError: boolean;
  label?: string;
}

export function StatusBadge({ isLoading, isError, label }: StatusBadgeProps) {
  const dotClass = isLoading
    ? "bg-gold-500 animate-pulse"
    : isError
      ? "bg-rose-500"
      : "bg-teal-500";

  const pillClass = isLoading
    ? "border-gold-500/30 bg-gold-500/10 text-gold-400"
    : isError
      ? "border-rose-500/30 bg-rose-500/10 text-rose-300"
      : "border-teal-500/30 bg-teal-600/15 text-teal-400";

  const text =
    label ??
    (isLoading
      ? "Checking API"
      : isError
        ? "Backend Offline"
        : "API Connected");

  return (
    <span
      className={cn(
        "inline-flex shrink-0 whitespace-nowrap items-center gap-2 rounded-full border px-3 py-1 text-xs font-medium tracking-wide transition-colors duration-200",
        pillClass,
      )}
    >
      <span className={cn("h-2 w-2 rounded-full", dotClass)} />
      {text}
    </span>
  );
}
