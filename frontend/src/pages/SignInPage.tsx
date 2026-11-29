import { useState, type FormEvent } from "react";
import { ArrowRight, CheckCircle2, Mail, RefreshCw, ShieldCheck } from "lucide-react";
import { Link, Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/apiClient";
import { requestMagicLink } from "../services/authService";
import type { MagicLinkResponse } from "../types/auth";

export function SignInPage() {
  const { isAuthenticated } = useAuth();
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [result, setResult] = useState<MagicLinkResponse | null>(null);

  if (isAuthenticated) {
    return <Navigate to="/account" replace />;
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setErrorMessage(null);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !trimmedEmail.includes("@") || !trimmedEmail.includes(".")) {
      setErrorMessage("Please enter a valid email address.");
      return;
    }

    setIsSubmitting(true);
    try {
      const response = await requestMagicLink({
        email: trimmedEmail,
        display_name: displayName.trim() || undefined,
        redirect_to: `${window.location.origin}/auth/callback`,
      });
      setResult(response);
    } catch (err) {
      setErrorMessage(extractApiErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleResend() {
    if (!email.trim()) return;
    setErrorMessage(null);
    setIsSubmitting(true);
    try {
      const response = await requestMagicLink({
        email: email.trim(),
        display_name: displayName.trim() || undefined,
        redirect_to: `${window.location.origin}/auth/callback`,
      });
      setResult(response);
    } catch (err) {
      setErrorMessage(extractApiErrorMessage(err));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-2xl py-6 sm:py-10">
      <div className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-10">
        <div className="mb-6">
          <span className="inline-flex items-center gap-2 rounded-full border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1 text-xs font-semibold tracking-[0.14em] text-terracotta-600 uppercase dark:text-gold-400">
            <ShieldCheck className="h-3.5 w-3.5" />
            Passwordless Sign-In
          </span>
          <h1 className="mt-4 font-display text-3xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-4xl">
            Access Your Curated Dubai Portfolio
          </h1>
          <p className="mt-2.5 text-base leading-relaxed text-[var(--color-text-subtle)]">
            Enter your email address to receive a secure, one-time sign-in link. No password required.
          </p>
        </div>

        {result ? (
          <div className="space-y-5 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] p-6">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="mt-0.5 h-6 w-6 shrink-0 text-forest-700 dark:text-gold-400" />
              <div className="space-y-1.5">
                <h2 className="font-display text-xl font-semibold text-[var(--color-text-title)]">
                  {result.status === "rate_limited"
                    ? "Too Many Requests"
                    : "Verification Link Ready"}
                </h2>
                <p className="text-sm leading-relaxed text-[var(--color-text-body)]">
                  {result.message}
                </p>
                <p className="text-xs text-[var(--color-text-subtle)]">
                  Recipient: <span className="font-medium text-[var(--color-text-title)]">{result.email}</span> · Delivery status: <span className="font-medium">{result.delivery_status}</span>
                </p>
              </div>
            </div>

            {result.dev_magic_link && (
              <div className="rounded-xl border border-amber-300/70 bg-amber-50/80 p-4 text-sm text-amber-950 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-100">
                <p className="font-medium">Local Development Mode (Resend Dry-Run)</p>
                <p className="mt-1 text-xs opacity-90">
                  Live email delivery is disabled because <code>RESEND_API_KEY</code> is not configured. Open the verification link directly:
                </p>
                <a
                  href={result.dev_magic_link}
                  className="mt-3 inline-flex items-center gap-2 rounded-full bg-forest-800 px-4 py-2 text-xs font-semibold text-white hover:bg-forest-700"
                >
                  Verify &amp; Sign In Now
                  <ArrowRight className="h-3.5 w-3.5" />
                </a>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="button"
                onClick={handleResend}
                disabled={isSubmitting}
                className="inline-flex items-center gap-2 rounded-full border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-2 text-sm font-medium text-[var(--color-text-title)] transition-colors hover:border-forest-700 disabled:opacity-60"
              >
                <RefreshCw className="h-4 w-4" />
                Resend Verification Link
              </button>
              <button
                type="button"
                onClick={() => setResult(null)}
                className="text-sm font-medium text-[var(--color-text-subtle)] hover:text-[var(--color-text-title)]"
              >
                Use a different email
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            <div>
              <label
                htmlFor="signin-email"
                className="mb-1.5 block text-sm font-medium text-[var(--color-text-title)]"
              >
                Email Address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-[var(--color-text-subtle)]" />
                <input
                  id="signin-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] py-3 pr-4 pl-11 text-base text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-800 focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="signin-name"
                className="mb-1.5 block text-sm font-medium text-[var(--color-text-title)]"
              >
                Your Name <span className="text-xs font-normal text-[var(--color-text-subtle)]">(optional, for personalized summaries)</span>
              </label>
              <input
                id="signin-name"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="e.g. Layla Al Mansoor"
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-3 text-base text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-800 focus:outline-none"
              />
            </div>

            {errorMessage && (
              <div
                role="alert"
                className="rounded-xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-200"
              >
                {errorMessage}
              </div>
            )}

            <button
              type="submit"
              disabled={isSubmitting}
              className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-forest-800 px-6 py-3.5 text-base font-semibold text-white shadow-xs transition-colors hover:bg-forest-700 disabled:opacity-60"
            >
              {isSubmitting ? "Sending Verification Link..." : "Send Sign-In Link"}
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>
        )}

        <div className="mt-6 border-t border-[var(--color-border-card)] pt-5 text-xs leading-relaxed text-[var(--color-text-subtle)]">
          By signing in, your saved properties and Buy/Rent preferences remain private to your verified email account.{" "}
          <Link to="/discover" className="font-medium text-forest-800 underline dark:text-gold-400">
            Continue browsing without signing in
          </Link>
          .
        </div>
      </div>
    </div>
  );
}
