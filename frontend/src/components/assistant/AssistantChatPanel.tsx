import { useEffect, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Mail,
  Send,
  ShieldAlert,
  Trash2,
  User,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useSession, type AssistantMessageItem } from "../../context/SessionContext";
import { extractApiErrorMessage } from "../../services/apiClient";
import { sendAssistantMessage } from "../../services/assistantService";
import { sendConversationSummaryEmail } from "../../services/authService";
import type { AssistantChatResponse, CitationItem, GroundingMetadata } from "../../types/assistant";
import {
  formatBedrooms,
  formatPercent,
  formatPropertyPriceOrRent,
} from "../../utils/formatters";
import { DemoBadge } from "../common/DemoBadge";
import { CitationText } from "./CitationText";
import { SourceDrawer } from "./SourceDrawer";

const BUY_STARTER_QUESTIONS: readonly string[] = [
  "Why was this property recommended?",
  "Does it have metro access?",
  "Explain the rental yield.",
  "Compare the first two properties.",
  "What does the match percentage mean?",
  "Which community is suitable for family living?",
];

const RENT_STARTER_QUESTIONS: readonly string[] = [
  "What are the lease terms and cheques required?",
  "Can I rent a furnished apartment for 6 months?",
  "Which rental properties are closest to metro?",
  "Are chiller fees or utilities included in rent?",
  "Compare the first two rental properties.",
  "What are the typical security deposits in Dubai?",
];

interface AssistantChatPanelProps {
  initialPropertyId?: string | null;
}

function EmailConversationSummaryButton({
  messages,
  scopedPropertyIds,
  isRent,
}: {
  messages: AssistantMessageItem[];
  scopedPropertyIds: string[];
  isRent: boolean;
}) {
  const { isAuthenticated, sessionToken } = useAuth();
  const [status, setStatus] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  if (!isAuthenticated || !sessionToken) {
    return (
      <Link
        to="/signin"
        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1.5 text-xs font-medium text-[var(--color-text-title)] transition-colors hover:border-forest-800"
      >
        <Mail className="h-3.5 w-3.5" />
        Sign in to Email Summary
      </Link>
    );
  }

  return (
    <div className="flex items-center gap-2">
      <button
        type="button"
        disabled={sending}
        onClick={async () => {
          setSending(true);
          setStatus(null);
          try {
            const resp = await sendConversationSummaryEmail(sessionToken, {
              title: `Dubai ${isRent ? "Rental" : "Purchase"} AI Consultation`,
              turns: messages.map((m) => ({
                role: m.role,
                content: m.content,
              })),
              recommended_property_ids: scopedPropertyIds,
            });
            setStatus(resp.message);
          } catch (err) {
            setStatus(extractApiErrorMessage(err));
          } finally {
            setSending(false);
          }
        }}
        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1.5 text-xs font-medium text-[var(--color-text-title)] transition-colors hover:border-forest-800 disabled:opacity-60"
      >
        <Mail className="h-3.5 w-3.5 text-forest-800 dark:text-gold-400" />
        {sending ? "Emailing..." : "Email Conversation Summary"}
      </button>
      {status && (
        <span className="text-xs font-medium text-forest-800 dark:text-gold-400">
          {status}
        </span>
      )}
    </div>
  );
}

function GroundingStatusPill({ metadata }: { metadata: GroundingMetadata }) {
  if (metadata.abstained) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800 dark:border-amber-500/40 dark:bg-amber-900/40 dark:text-amber-300">
        <ShieldAlert className="h-3 w-3" />
        Abstained (Insufficient Evidence)
      </span>
    );
  }
  if (metadata.citation_validation === "failed" || metadata.fallback_used || metadata.guard_status !== "passed") {
    return (
      <span
        title="Extractive fallback from retrieved SQLite & KB sources (live Gemini generation was not used for this turn)"
        className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-900 dark:border-amber-500/40 dark:bg-amber-900/40 dark:text-amber-300"
      >
        <AlertTriangle className="h-3 w-3" />
        Deterministic Grounded Fallback
      </span>
    );
  }
  return (
    <span
      title="Live Gemini grounded response"
      className="inline-flex items-center gap-1 rounded-full border border-forest-600/30 bg-forest-800/10 px-2.5 py-0.5 text-[11px] font-semibold text-forest-800 dark:border-forest-500/40 dark:bg-forest-900/40 dark:text-emerald-300"
    >
      <CheckCircle2 className="h-3 w-3" />
      Verified Grounded Response
    </span>
  );
}

export function AssistantChatPanel({ initialPropertyId }: AssistantChatPanelProps) {
  const {
    assistantSessionId,
    assistantMessages,
    appendAssistantMessage,
    clearAssistantMessages,
    latestSearch,
    comparisonIds,
    activePurpose,
    setActivePurpose,
  } = useSession();

  const [inputValue, setInputValue] = useState("");
  const [selectedCitation, setSelectedCitation] = useState<CitationItem | null>(null);
  const [scopedPropertyIds, setScopedPropertyIds] = useState<string[]>(() => {
    if (initialPropertyId) {
      return [initialPropertyId];
    }
    if (comparisonIds.length > 0) {
      return comparisonIds;
    }
    if (latestSearch?.results.length) {
      return latestSearch.results.slice(0, 3).map((r) => r.property.id);
    }
    return [];
  });

  useEffect(() => {
    if (initialPropertyId) {
      setScopedPropertyIds([initialPropertyId]);
    }
  }, [initialPropertyId]);

  const isRent = activePurpose === "rent";
  const starterQuestions = isRent ? RENT_STARTER_QUESTIONS : BUY_STARTER_QUESTIONS;

  const chatMutation = useMutation<AssistantChatResponse, unknown, string>({
    mutationFn: (messageText: string) =>
      sendAssistantMessage({
        session_id: assistantSessionId,
        message: messageText,
        active_search_id: latestSearch?.search_id ?? null,
        active_property_ids: scopedPropertyIds,
        listing_purpose: activePurpose,
      }),
    onSuccess: (response) => {
      if (response.referenced_property_ids.length > 0) {
        setScopedPropertyIds(response.referenced_property_ids);
      }
      if (response.listing_purpose && response.listing_purpose !== activePurpose) {
        setActivePurpose(response.listing_purpose);
      }
      appendAssistantMessage({
        id: response.turn_id,
        role: "assistant",
        content: response.answer,
        timestamp: new Date().toISOString(),
        response,
      });
    },
    onError: (err) => {
      appendAssistantMessage({
        id: `err-${Date.now()}`,
        role: "assistant",
        content: "The assistant request could not be completed.",
        timestamp: new Date().toISOString(),
        error: extractApiErrorMessage(err),
      });
    },
  });

  const handleSend = (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || chatMutation.isPending) {
      return;
    }
    const userMsg: AssistantMessageItem = {
      id: `user-${Date.now()}`,
      role: "user",
      content: trimmed,
      timestamp: new Date().toISOString(),
    };
    appendAssistantMessage(userMsg);
    setInputValue("");
    chatMutation.mutate(trimmed);
  };

  const onFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    handleSend(inputValue);
  };

  return (
    <div className="space-y-6">
      {/* Session Context Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-5 py-4 shadow-xs">
        <div className="space-y-1">
          <p className="text-xs font-semibold tracking-wider text-forest-700 dark:text-gold-400 uppercase">
            Active Scope ({isRent ? "Rent" : "Buy"})
          </p>
          <p className="text-xs text-[var(--color-text-body)]">
            {scopedPropertyIds.length > 0 ? (
              <>
                Active property focus:{" "}
                <span className="font-mono font-medium text-[var(--color-text-title)]">
                  {scopedPropertyIds.join(", ")}
                </span>
              </>
            ) : (
              `No property selected yet — ask about a Dubai community, ${isRent ? "rental rates" : "rental yields"}, or run a search.`
            )}
          </p>
        </div>

        {assistantMessages.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            <EmailConversationSummaryButton
              messages={assistantMessages}
              scopedPropertyIds={scopedPropertyIds}
              isRent={isRent}
            />
            <button
              type="button"
              onClick={clearAssistantMessages}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-3.5 py-1.5 text-xs font-medium text-[var(--color-text-body)] transition-colors hover:border-rose-400/50 hover:text-rose-500"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Clear Chat
            </button>
          </div>
        )}
      </div>

      {/* Main Conversation Window */}
      <div className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] text-[var(--color-text-body)] shadow-sm">
        <div className="max-h-[580px] min-h-[340px] space-y-5 overflow-y-auto p-6">
          {assistantMessages.length === 0 && (
            <div className="space-y-4 py-8 text-center">
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-forest-850 text-gold-400 shadow-sm">
                <Bot className="h-6 w-6" />
              </div>
              <div>
                <h2 className="font-display text-2xl font-bold text-[var(--color-text-title)]">
                  How can I help with your Dubai property search?
                </h2>
                <p className="mx-auto mt-2 max-w-xl text-[15px] leading-relaxed text-[var(--color-text-subtle)]">
                  Ask about specific homes, rental terms, neighborhood lifestyle, or
                  comparisons. Click any citation pill such as [S1] to inspect the
                  supporting source.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2.5 pt-2">
                {starterQuestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={chatMutation.isPending}
                    onClick={() => handleSend(q)}
                    className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-[15px] font-medium text-[var(--color-text-title)] transition-colors hover:border-forest-600/50 hover:text-forest-700 disabled:opacity-50 dark:hover:text-gold-400"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {assistantMessages.map((msg) => (
            <div
              key={msg.id}
              className={
                msg.role === "user" ? "flex justify-end" : "flex justify-start"
              }
            >
              {msg.role === "user" ? (
                <div className="flex max-w-xl items-start gap-3 rounded-2xl bg-forest-800 px-5 py-3.5 text-[17px] leading-relaxed text-white shadow-xs">
                  <User className="mt-1 h-4 w-4 shrink-0 text-gold-400" />
                  <p>{msg.content}</p>
                </div>
              ) : (
                <div className="w-full max-w-3xl space-y-4 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/60 p-6 shadow-2xs">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--color-border-card)] pb-3">
                    <div className="flex items-center gap-2">
                      <Bot className="h-4 w-4 text-forest-700 dark:text-emerald-400" />
                      <span className="text-sm font-semibold text-[var(--color-text-title)]">
                        AI Assistant
                      </span>
                      {msg.response && (
                        <span className="rounded-md bg-[var(--color-bg-card)] px-2.5 py-0.5 font-mono text-xs text-[var(--color-text-subtle)] uppercase">
                          {msg.response.intent.replace("_", " ")}
                        </span>
                      )}
                    </div>

                    {msg.response && (
                      <GroundingStatusPill metadata={msg.response.grounding_metadata} />
                    )}
                  </div>

                  {msg.error ? (
                    <p role="alert" className="text-[16px] text-rose-600 dark:text-rose-400">
                      Error: {msg.error}
                    </p>
                  ) : (
                    <div className="whitespace-pre-line text-[17px] leading-relaxed text-[var(--color-text-title)]">
                      <CitationText
                        text={msg.content}
                        citations={msg.response?.citations ?? []}
                        onCitationClick={setSelectedCitation}
                      />
                    </div>
                  )}

                  {msg.response && msg.response.citations.length > 0 && (
                    <div className="flex flex-wrap items-center gap-2 pt-1">
                      <span className="text-sm font-medium text-[var(--color-text-subtle)]">
                        Sources:
                      </span>
                      {msg.response.citations.map((cite) => (
                        <button
                          key={cite.chunk_id}
                          type="button"
                          onClick={() => setSelectedCitation(cite)}
                          className="rounded-lg border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3 py-1 text-sm text-[var(--color-text-body)] transition-colors hover:border-forest-600/40 hover:text-forest-700 dark:hover:text-gold-400"
                        >
                          <span className="font-mono font-semibold text-forest-700 dark:text-emerald-400">
                            [{cite.source_label}]
                          </span>{" "}
                          {cite.title}
                        </button>
                      ))}
                    </div>
                  )}

                  {msg.response && msg.response.property_cards.length > 0 && (
                    <div className="space-y-2.5 border-t border-[var(--color-border-card)] pt-3.5">
                      <p className="text-sm font-semibold text-[var(--color-text-subtle)]">
                        Referenced Properties
                      </p>
                      <div className="grid gap-3 sm:grid-cols-2">
                        {msg.response.property_cards.map((card) => (
                          <Link
                            key={card.id}
                            to={`/properties/${encodeURIComponent(card.id)}`}
                            className="block rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-4 transition-colors hover:border-forest-600/40"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <DemoBadge label="Verified Listing" />
                              <span className="font-mono text-xs text-[var(--color-text-subtle)]">
                                {card.id}
                              </span>
                            </div>
                            <p className="mt-2 font-display text-base font-semibold text-[var(--color-text-title)]">
                              {card.title}
                            </p>
                            <p className="mt-1 text-sm text-[var(--color-text-body)]">
                              {card.community} · {formatBedrooms(card.bedrooms)} ·{" "}
                              {formatPropertyPriceOrRent(card)}
                              {card.rental_yield != null && card.rental_yield > 0 && (
                                <> · Yield {formatPercent(card.rental_yield)}</>
                              )}
                            </p>
                          </Link>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.response && msg.response.follow_up_suggestions.length > 0 && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      {msg.response.follow_up_suggestions.map((suggestion) => (
                        <button
                          key={suggestion}
                          type="button"
                          disabled={chatMutation.isPending}
                          onClick={() => handleSend(suggestion)}
                          className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-3.5 py-1.5 text-sm font-medium text-[var(--color-text-body)] transition-colors hover:border-forest-600/50 hover:text-forest-700 dark:hover:text-gold-400"
                        >
                          {suggestion}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}

          {chatMutation.isPending && (
            <div className="flex justify-start" role="status" aria-live="polite">
              <div className="flex items-center gap-3 rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-5 py-3.5 text-[15px] text-[var(--color-text-body)]">
                <span className="inline-flex items-center gap-1" aria-hidden="true">
                  <span className="h-2 w-2 animate-bounce rounded-full bg-forest-700 [animation-delay:-0.3s] dark:bg-emerald-400" />
                  <span className="h-2 w-2 animate-bounce rounded-full bg-forest-700 [animation-delay:-0.15s] dark:bg-emerald-400" />
                  <span className="h-2 w-2 animate-bounce rounded-full bg-forest-700 dark:bg-emerald-400" />
                </span>
                Finding relevant properties...
              </div>
            </div>
          )}
        </div>

        {/* Input Footer */}
        <form
          onSubmit={onFormSubmit}
          className="flex flex-col gap-3 border-t border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/80 p-5 sm:flex-row"
        >
          <label htmlFor="assistant-chat-input" className="sr-only">
            Ask the AI Property Assistant
          </label>
          <input
            id="assistant-chat-input"
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder={
              isRent
                ? "Ask about a property, rental rates, lease terms, cheques, or Dubai neighborhoods..."
                : "Ask about a property, purchase prices, yield formulas, metro access, or comparisons..."
            }
            className="flex-1 rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-3.5 text-[17px] text-[var(--color-text-title)] placeholder:text-[var(--color-text-subtle)] focus:border-forest-700 focus:outline-none transition-colors"
          />
          <button
            type="submit"
            disabled={chatMutation.isPending || !inputValue.trim()}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-forest-800 px-6 py-3.5 text-base font-semibold text-white transition-colors hover:bg-forest-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            Send
          </button>
        </form>
      </div>

      <SourceDrawer
        citation={selectedCitation}
        sessionId={assistantSessionId}
        onClose={() => setSelectedCitation(null)}
      />
    </div>
  );
}
