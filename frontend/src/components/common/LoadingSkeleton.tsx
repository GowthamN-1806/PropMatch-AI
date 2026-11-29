interface LoadingSkeletonProps {
  count?: number;
}

export function LoadingSkeleton({ count = 3 }: LoadingSkeletonProps) {
  return (
    <div className="grid gap-6 md:grid-cols-2">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="animate-pulse rounded-2xl border border-warm-200 bg-warm-50 p-6"
        >
          <div className="h-36 rounded-xl bg-warm-200/70" />
          <div className="mt-5 h-5 w-3/4 rounded bg-warm-200/80" />
          <div className="mt-2 h-4 w-1/2 rounded bg-warm-200/60" />
          <div className="mt-5 grid grid-cols-3 gap-3">
            <div className="h-12 rounded-lg bg-warm-200/70" />
            <div className="h-12 rounded-lg bg-warm-200/70" />
            <div className="h-12 rounded-lg bg-warm-200/70" />
          </div>
          <div className="mt-5 h-16 rounded-lg bg-warm-200/60" />
        </div>
      ))}
    </div>
  );
}
