import { useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2 } from "lucide-react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/apiClient";

export function AuthCallbackPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { completeVerification } = useAuth();
  const attemptedRef = useRef(false);

  const [status, setStatus] = useState<"verifying" | "success" | "error">("verifying");
  const [message, setMessage] = useState<string>("Verifying your secure sign-in link...");
  const [migratedCount, setMigratedCount] = useState<number>(0);

  useEffect(() => {
    if (attemptedRef.current) return;
    attemptedRef.current = true;

    const queryToken = searchParams.get("token");
    const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const supabaseAccessToken = hashParams.get("access_token");

    if (!queryToken && !supabaseAccessToken) {
      setStatus("error");
      setMessage("Verification token is missing or invalid. Please request a new sign-in link.");
      return;
    }

    completeVerification({
      token: queryToken || undefined,
      supabaseAccessToken: supabaseAccessToken || undefined,
    })
      .then((session) => {
        setStatus("success");
        setMigratedCount(session.migrated_saved_count);
        setMessage(
          session.is_new_account
            ? "Your email is verified and your PropMatch AI account is ready."
            : "Welcome back! Your account session is active.",
        );
        window.setTimeout(() => {
          navigate("/account", { replace: true });
        }, 900);
      })
      .catch((err) => {
        setStatus("error");
        setMessage(extractApiErrorMessage(err));
      });
  }, [completeVerification, navigate, searchParams]);

  return (
    <div className="mx-auto w-full max-w-xl py-10">
      <div className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-8 text-center shadow-sm">
        {status === "verifying" && (
          <div className="space-y-4">
            <Loader2 className="mx-auto h-10 w-10 animate-spin text-forest-800 dark:text-gold-400" />
            <h1 className="font-display text-2xl font-bold text-[var(--color-text-title)]">
              Verifying Your Email
            </h1>
            <p className="text-sm text-[var(--color-text-subtle)]">{message}</p>
          </div>
        )}

        {status === "success" && (
          <div className="space-y-4">
            <CheckCircle2 className="mx-auto h-10 w-10 text-forest-700 dark:text-gold-400" />
            <h1 className="font-display text-2xl font-bold text-[var(--color-text-title)]">
              Email Verified
            </h1>
            <p className="text-sm text-[var(--color-text-body)]">{message}</p>
            {migratedCount > 0 && (
              <p className="text-xs font-medium text-forest-800 dark:text-gold-400">
                Synced {migratedCount} saved {migratedCount === 1 ? "property" : "properties"} to your account.
              </p>
            )}
            <Link
              to="/account"
              className="mt-2 inline-flex items-center justify-center rounded-full bg-forest-800 px-6 py-2.5 text-sm font-semibold text-white"
            >
              Go to Account
            </Link>
          </div>
        )}

        {status === "error" && (
          <div className="space-y-4">
            <AlertCircle className="mx-auto h-10 w-10 text-red-600 dark:text-red-400" />
            <h1 className="font-display text-2xl font-bold text-[var(--color-text-title)]">
              Verification Failed
            </h1>
            <p className="text-sm text-red-700 dark:text-red-300">{message}</p>
            <Link
              to="/signin"
              className="mt-2 inline-flex items-center justify-center rounded-full bg-forest-800 px-6 py-2.5 text-sm font-semibold text-white"
            >
              Request a New Sign-In Link
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
