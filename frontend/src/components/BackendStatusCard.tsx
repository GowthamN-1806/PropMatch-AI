import { useHealthCheck } from "../hooks/useHealthCheck";
import { API_BASE_URL, extractApiErrorMessage } from "../services/apiClient";
import { cn } from "../utils/cn";

export function BackendStatusCard() {
  const { data, isLoading, isFetching, isError, error, refetch, dataUpdatedAt } =
    useHealthCheck();

  const checkedTime =
    dataUpdatedAt > 0
      ? new Date(dataUpdatedAt).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        })
      : "—";

  return (
    <section
      aria-label="Backend System Status"
      className="rounded-2xl border border-warm-200 bg-warm-50 p-7 text-ink-900 shadow-sm sm:p-8"
    >
      <div className="flex flex-col justify-between gap-4 border-b border-warm-200 pb-6 sm:flex-row sm:items-center">
        <div>
          <p className="text-xs font-semibold tracking-[0.16em] text-teal-600 uppercase">
            System Connectivity
          </p>
          <h2 className="mt-1.5 text-xl font-semibold tracking-tight text-ink-900">
            Backend Health Verification
          </h2>
        </div>

        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className={cn(
            "inline-flex items-center justify-center rounded-lg border border-navy-900/15 bg-warm-100 px-4 py-2 text-sm font-medium text-ink-900 transition-colors duration-150",
            "hover:border-navy-900/30 hover:bg-warm-200/70 disabled:cursor-not-allowed disabled:opacity-60",
          )}
        >
          {isFetching ? "Verifying..." : "Verify Connection"}
        </button>
      </div>

      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        <div className="rounded-xl border border-warm-200/90 bg-warm-100/70 p-4">
          <p className="text-xs font-medium text-ink-400 uppercase">Status</p>
          <div className="mt-2 flex items-center gap-2">
            <span
              className={cn(
                "h-2.5 w-2.5 rounded-full",
                isLoading
                  ? "bg-gold-500 animate-pulse"
                  : isError
                    ? "bg-rose-600"
                    : "bg-teal-600",
              )}
            />
            <span className="text-base font-semibold capitalize text-ink-900">
              {isLoading ? "Checking..." : isError ? "Unreachable" : data?.status}
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-warm-200/90 bg-warm-100/70 p-4">
          <p className="text-xs font-medium text-ink-400 uppercase">
            Application
          </p>
          <p className="mt-2 text-base font-semibold text-ink-900">
            {isLoading ? "—" : isError ? "Unavailable" : data?.application}
          </p>
        </div>

        <div className="rounded-xl border border-warm-200/90 bg-warm-100/70 p-4">
          <p className="text-xs font-medium text-ink-400 uppercase">Version</p>
          <p className="mt-2 font-mono text-base font-medium text-ink-900">
            {isLoading ? "—" : isError ? "—" : `v${data?.version}`}
          </p>
        </div>
      </div>

      {isError && (
        <div
          role="alert"
          className="mt-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          <span className="font-semibold">Connection Error:</span>{" "}
          {extractApiErrorMessage(error)}
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-2 text-xs text-ink-600">
        <span className="font-mono">GET {API_BASE_URL}/api/health</span>
        <span>Last verified: {checkedTime}</span>
      </div>
    </section>
  );
}
