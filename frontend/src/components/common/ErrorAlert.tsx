import { AlertTriangle } from "lucide-react";

interface ErrorAlertProps {
  title?: string;
  message: string;
  onRetry?: () => void;
}

export function ErrorAlert({
  title = "Request Failed",
  message,
  onRetry,
}: ErrorAlertProps) {
  return (
    <div
      role="alert"
      className="flex flex-col justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-5 py-4 text-sm text-rose-900 sm:flex-row sm:items-center"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
        <div>
          <p className="font-semibold">{title}</p>
          <p className="mt-0.5 text-rose-800">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="shrink-0 rounded-lg border border-rose-300 bg-white px-3.5 py-1.5 text-xs font-medium text-rose-800 transition-colors hover:bg-rose-100"
        >
          Retry
        </button>
      )}
    </div>
  );
}
