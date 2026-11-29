import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, LogOut, Mail, Send, Shield, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/apiClient";
import {
  fetchCustomerEmailLogs,
  sendRecommendationsEmail,
  sendSavedSearchEmail,
} from "../services/authService";
import type { EmailDeliveryResponse } from "../types/auth";

export function AccountPage() {
  const { customer, sessionToken, isAuthenticated, isLoading, updatePreferences, signOut } = useAuth();

  const [displayName, setDisplayName] = useState("");
  const [purpose, setPurpose] = useState<"buy" | "rent">("buy");
  const [communitiesInput, setCommunitiesInput] = useState("");
  const [budgetMin, setBudgetMin] = useState("");
  const [budgetMax, setBudgetMax] = useState("");
  const [bedrooms, setBedrooms] = useState("");

  const [prefRecs, setPrefRecs] = useState(true);
  const [prefSavedSearch, setPrefSavedSearch] = useState(true);
  const [prefAiSummaries, setPrefAiSummaries] = useState(true);
  const [unsubscribedAll, setUnsubscribedAll] = useState(false);

  const [savedSearchQuery, setSavedSearchQuery] = useState("2 bedroom apartment in Dubai Marina");
  const [emailLogs, setEmailLogs] = useState<EmailDeliveryResponse[]>([]);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [isSendingEmail, setIsSendingEmail] = useState(false);

  useEffect(() => {
    if (!customer) return;
    setDisplayName(customer.display_name || "");
    setPurpose(customer.property_preferences.preferred_listing_purpose);
    setCommunitiesInput(customer.property_preferences.preferred_communities.join(", "));
    setBudgetMin(customer.property_preferences.budget_min?.toString() || "");
    setBudgetMax(customer.property_preferences.budget_max?.toString() || "");
    setBedrooms(customer.property_preferences.preferred_bedrooms?.toString() || "");
    setPrefRecs(customer.email_preferences.pref_personalized_recommendations);
    setPrefSavedSearch(customer.email_preferences.pref_saved_search_updates);
    setPrefAiSummaries(customer.email_preferences.pref_ai_summaries);
    setUnsubscribedAll(customer.email_preferences.unsubscribed_all_marketing);
  }, [customer]);

  useEffect(() => {
    if (!sessionToken) return;
    fetchCustomerEmailLogs(sessionToken)
      .then(setEmailLogs)
      .catch(() => {
        // Non-blocking audit log fetch
      });
  }, [sessionToken]);

  if (isLoading) {
    return (
      <div className="py-10">
        <div className="h-40 animate-pulse rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)]" />
      </div>
    );
  }

  if (!isAuthenticated || !customer || !sessionToken) {
    return (
      <div className="mx-auto max-w-xl py-10">
        <div className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-8 text-center">
          <h1 className="font-display text-3xl font-bold text-[var(--color-text-title)]">
            Sign In to Manage Your Account
          </h1>
          <p className="mt-2 text-sm text-[var(--color-text-subtle)]">
            Verify your email to sync saved properties, customize Buy/Rent alerts, and email yourself AI summaries.
          </p>
          <Link
            to="/signin"
            className="mt-5 inline-flex items-center justify-center rounded-full bg-forest-800 px-6 py-3 text-sm font-semibold text-white"
          >
            Sign In with Magic Link
          </Link>
        </div>
      </div>
    );
  }

  async function handleSavePreferences(event: FormEvent) {
    event.preventDefault();
    setStatusMessage(null);
    setErrorMessage(null);
    setIsSaving(true);
    try {
      const communities = communitiesInput
        .split(",")
        .map((c) => c.trim())
        .filter(Boolean);
      await updatePreferences({
        display_name: displayName.trim() || null,
        preferred_listing_purpose: purpose,
        preferred_communities: communities,
        budget_min: budgetMin ? Number(budgetMin) : null,
        budget_max: budgetMax ? Number(budgetMax) : null,
        preferred_bedrooms: bedrooms ? Number(bedrooms) : null,
        pref_personalized_recommendations: prefRecs,
        pref_saved_search_updates: prefSavedSearch,
        pref_ai_summaries: prefAiSummaries,
        unsubscribed_all_marketing: unsubscribedAll,
      });
      setStatusMessage("Account and email preferences saved.");
    } catch (err) {
      setErrorMessage(extractApiErrorMessage(err));
    } finally {
      setIsSaving(false);
    }
  }

  async function handleSendRecommendations() {
    if (!sessionToken) return;
    setStatusMessage(null);
    setErrorMessage(null);
    setIsSendingEmail(true);
    try {
      const resp = await sendRecommendationsEmail(sessionToken, { listing_purpose: purpose, top_k: 5 });
      setStatusMessage(resp.message);
      const logs = await fetchCustomerEmailLogs(sessionToken);
      setEmailLogs(logs);
    } catch (err) {
      setErrorMessage(extractApiErrorMessage(err));
    } finally {
      setIsSendingEmail(false);
    }
  }

  async function handleSendSavedSearch() {
    if (!sessionToken || !savedSearchQuery.trim()) return;
    setStatusMessage(null);
    setErrorMessage(null);
    setIsSendingEmail(true);
    try {
      const resp = await sendSavedSearchEmail(sessionToken, {
        query: savedSearchQuery.trim(),
        listing_purpose: purpose,
        top_k: 5,
      });
      setStatusMessage(resp.message);
      const logs = await fetchCustomerEmailLogs(sessionToken);
      setEmailLogs(logs);
    } catch (err) {
      setErrorMessage(extractApiErrorMessage(err));
    } finally {
      setIsSendingEmail(false);
    }
  }

  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-4 rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 sm:flex-row sm:items-center sm:p-8">
        <div>
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold tracking-[0.14em] text-terracotta-600 uppercase dark:text-gold-400">
            <Shield className="h-3.5 w-3.5" />
            Verified Customer Account
          </span>
          <h1 className="mt-2 font-display text-3xl font-bold text-[var(--color-text-title)]">
            {customer.display_name || customer.email}
          </h1>
          <p className="mt-1 text-sm text-[var(--color-text-subtle)]">
            {customer.email} · Essential account security notifications active
          </p>
        </div>

        <button
          type="button"
          onClick={() => void signOut()}
          className="inline-flex items-center gap-2 self-start rounded-full border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-5 py-2.5 text-sm font-medium text-[var(--color-text-title)] transition-colors hover:border-red-500 hover:text-red-700 sm:self-auto"
        >
          <LogOut className="h-4 w-4" />
          Sign Out
        </button>
      </div>

      {statusMessage && (
        <div className="flex items-center gap-2 rounded-2xl border border-forest-700/30 bg-forest-50/70 px-5 py-3.5 text-sm text-forest-900 dark:bg-forest-950/30 dark:text-forest-100">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          {statusMessage}
        </div>
      )}

      {errorMessage && (
        <div className="rounded-2xl border border-red-300 bg-red-50 px-5 py-3.5 text-sm text-red-800 dark:border-red-500/40 dark:bg-red-950/30 dark:text-red-200">
          {errorMessage}
        </div>
      )}

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-3">
        <form
          onSubmit={handleSavePreferences}
          className="space-y-6 rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 sm:p-8 lg:col-span-2"
        >
          <div>
            <h2 className="font-display text-2xl font-semibold text-[var(--color-text-title)]">
              Property &amp; Email Preferences
            </h2>
            <p className="mt-1 text-sm text-[var(--color-text-subtle)]">
              Control your Dubai search profile and which personalized emails PropMatch AI may send you.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="pref-name" className="mb-1 block text-xs font-semibold uppercase tracking-wider text-[var(--color-text-subtle)]">
                Display Name
              </label>
              <input
                id="pref-name"
                type="text"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2.5 text-sm text-[var(--color-text-title)]"
              />
            </div>

            <div>
              <label htmlFor="pref-purpose" className="mb-1 block text-xs font-semibold uppercase tracking-wider text-[var(--color-text-subtle)]">
                Preferred Mode
              </label>
              <select
                id="pref-purpose"
                value={purpose}
                onChange={(e) => setPurpose(e.target.value === "rent" ? "rent" : "buy")}
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2.5 text-sm text-[var(--color-text-title)]"
              >
                <option value="buy">Buy</option>
                <option value="rent">Rent</option>
              </select>
            </div>

            <div className="sm:col-span-2">
              <label htmlFor="pref-communities" className="mb-1 block text-xs font-semibold uppercase tracking-wider text-[var(--color-text-subtle)]">
                Preferred Communities (comma-separated)
              </label>
              <input
                id="pref-communities"
                type="text"
                value={communitiesInput}
                onChange={(e) => setCommunitiesInput(e.target.value)}
                placeholder="Dubai Marina, Downtown Dubai, Palm Jumeirah"
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2.5 text-sm text-[var(--color-text-title)]"
              />
            </div>

            <div>
              <label htmlFor="pref-budget-min" className="mb-1 block text-xs font-semibold uppercase tracking-wider text-[var(--color-text-subtle)]">
                Min Budget (AED)
              </label>
              <input
                id="pref-budget-min"
                type="number"
                min={0}
                value={budgetMin}
                onChange={(e) => setBudgetMin(e.target.value)}
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2.5 text-sm text-[var(--color-text-title)]"
              />
            </div>

            <div>
              <label htmlFor="pref-budget-max" className="mb-1 block text-xs font-semibold uppercase tracking-wider text-[var(--color-text-subtle)]">
                Max Budget (AED)
              </label>
              <input
                id="pref-budget-max"
                type="number"
                min={0}
                value={budgetMax}
                onChange={(e) => setBudgetMax(e.target.value)}
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2.5 text-sm text-[var(--color-text-title)]"
              />
            </div>

            <div>
              <label htmlFor="pref-bedrooms" className="mb-1 block text-xs font-semibold uppercase tracking-wider text-[var(--color-text-subtle)]">
                Preferred Bedrooms
              </label>
              <input
                id="pref-bedrooms"
                type="number"
                min={0}
                max={20}
                value={bedrooms}
                onChange={(e) => setBedrooms(e.target.value)}
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-2.5 text-sm text-[var(--color-text-title)]"
              />
            </div>
          </div>

          <div className="space-y-3 border-t border-[var(--color-border-card)] pt-5">
            <h3 className="font-display text-lg font-semibold text-[var(--color-text-title)]">
              Email Notification Controls
            </h3>

            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={prefRecs}
                disabled={unsubscribedAll}
                onChange={(e) => setPrefRecs(e.target.checked)}
                className="mt-1 h-4 w-4 accent-forest-800"
              />
              <span>
                <strong className="text-[var(--color-text-title)]">Personalized Property Recommendations</strong>
                <span className="block text-xs text-[var(--color-text-subtle)]">
                  Curated Buy or Rent residences matching your saved homes and preferences.
                </span>
              </span>
            </label>

            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={prefSavedSearch}
                disabled={unsubscribedAll}
                onChange={(e) => setPrefSavedSearch(e.target.checked)}
                className="mt-1 h-4 w-4 accent-forest-800"
              />
              <span>
                <strong className="text-[var(--color-text-title)]">Saved Search Updates</strong>
                <span className="block text-xs text-[var(--color-text-subtle)]">
                  Receive top matching listings for your saved natural-language queries.
                </span>
              </span>
            </label>

            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={prefAiSummaries}
                onChange={(e) => setPrefAiSummaries(e.target.checked)}
                className="mt-1 h-4 w-4 accent-forest-800"
              />
              <span>
                <strong className="text-[var(--color-text-title)]">On-Demand AI Property &amp; Consultation Summaries</strong>
                <span className="block text-xs text-[var(--color-text-subtle)]">
                  Sent only when you explicitly click “Email Summary”.
                </span>
              </span>
            </label>

            <label className="flex items-start gap-3 text-sm">
              <input
                type="checkbox"
                checked={unsubscribedAll}
                onChange={(e) => setUnsubscribedAll(e.target.checked)}
                className="mt-1 h-4 w-4 accent-terracotta-600"
              />
              <span>
                <strong className="text-terracotta-700 dark:text-terracotta-400">Unsubscribe from all marketing emails</strong>
                <span className="block text-xs text-[var(--color-text-subtle)]">
                  Essential sign-in verification emails remain active for account security.
                </span>
              </span>
            </label>
          </div>

          <button
            type="submit"
            disabled={isSaving}
            className="inline-flex items-center gap-2 rounded-full bg-forest-800 px-6 py-3 text-sm font-semibold text-white transition-colors hover:bg-forest-700 disabled:opacity-60"
          >
            {isSaving ? "Saving..." : "Save Preferences"}
          </button>
        </form>

        <div className="space-y-6">
          <div className="space-y-4 rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6">
            <div className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-terracotta-600 dark:text-gold-400" />
              <h2 className="font-display text-xl font-semibold text-[var(--color-text-title)]">
                Personalized Email Digest
              </h2>
            </div>
            <p className="text-xs leading-relaxed text-[var(--color-text-subtle)]">
              Send yourself an immediate email with your top {purpose.toUpperCase()} recommendations or a saved search digest.
            </p>

            <button
              type="button"
              disabled={isSendingEmail}
              onClick={handleSendRecommendations}
              className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-forest-800 px-4 py-2.5 text-sm font-semibold text-white hover:bg-forest-700 disabled:opacity-60"
            >
              <Mail className="h-4 w-4" />
              Email My Recommendations
            </button>

            <div className="space-y-2 border-t border-[var(--color-border-card)] pt-4">
              <label htmlFor="saved-search-query" className="block text-xs font-medium text-[var(--color-text-title)]">
                Saved Search Query
              </label>
              <input
                id="saved-search-query"
                type="text"
                value={savedSearchQuery}
                onChange={(e) => setSavedSearchQuery(e.target.value)}
                className="w-full rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3 py-2 text-xs text-[var(--color-text-title)]"
              />
              <button
                type="button"
                disabled={isSendingEmail}
                onClick={handleSendSavedSearch}
                className="inline-flex w-full items-center justify-center gap-2 rounded-full border border-forest-800 px-4 py-2 text-xs font-semibold text-forest-800 hover:bg-forest-50 dark:border-gold-400 dark:text-gold-400"
              >
                <Send className="h-3.5 w-3.5" />
                Email Saved Search Matches
              </button>
            </div>
          </div>

          <div className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6">
            <h3 className="font-display text-lg font-semibold text-[var(--color-text-title)]">
              Recent Email Activity
            </h3>
            {emailLogs.length === 0 ? (
              <p className="mt-2 text-xs text-[var(--color-text-subtle)]">No email activity recorded yet.</p>
            ) : (
              <ul className="mt-3 space-y-2.5">
                {emailLogs.slice(0, 6).map((log) => (
                  <li
                    key={log.email_log_id}
                    className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-[var(--color-text-title)]">{log.email_type}</span>
                      <span className="rounded-full border border-[var(--color-border-card)] px-2 py-0.5 text-[10px] uppercase">
                        {log.status}
                      </span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
