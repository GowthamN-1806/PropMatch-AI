import { useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { extractApiErrorMessage } from "../services/apiClient";
import { unsubscribeWithToken } from "../services/authService";

export function UnsubscribePage() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get("token");
  const [status, setStatus] = useState<"loading" | "done" | "error">("loading");
  const [message, setMessage] = useState("Updating your email preferences...");
  const [email, setEmail] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setStatus("error");
      setMessage("Unsubscribe token is missing.");
      return;
    }
    unsubscribeWithToken(token, "marketing")
      .then((res) => {
        setStatus("done");
        setEmail(res.email);
        setMessage(res.message);
      })
      .catch((err) => {
        setStatus("error");
        setMessage(extractApiErrorMessage(err));
      });
  }, [token]);

  return (
    <div className="mx-auto max-w-xl py-10">
      <div className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-8 text-center">
        {status === "loading" && (
          <div className="space-y-3">
            <Loader2 className="mx-auto h-9 w-9 animate-spin text-forest-800 dark:text-gold-400" />
            <p className="text-sm text-[var(--color-text-subtle)]">{message}</p>
          </div>
        )}
        {status === "done" && (
          <div className="space-y-3">
            <CheckCircle2 className="mx-auto h-10 w-10 text-forest-700 dark:text-gold-400" />
            <h1 className="font-display text-2xl font-bold text-[var(--color-text-title)]">
              Unsubscribed from Marketing Emails
            </h1>
            {email && <p className="text-sm font-medium text-[var(--color-text-title)]">{email}</p>}
            <p className="text-sm text-[var(--color-text-subtle)]">{message}</p>
            <Link
              to="/account"
              className="mt-3 inline-flex rounded-full bg-forest-800 px-5 py-2.5 text-sm font-semibold text-white"
            >
              Manage Account Preferences
            </Link>
          </div>
        )}
        {status === "error" && (
          <div className="space-y-3">
            <AlertCircle className="mx-auto h-10 w-10 text-red-600" />
            <h1 className="font-display text-2xl font-bold text-[var(--color-text-title)]">
              Unable to Unsubscribe
            </h1>
            <p className="text-sm text-red-700 dark:text-red-300">{message}</p>
          </div>
        )}
      </div>
    </div>
  );
}
