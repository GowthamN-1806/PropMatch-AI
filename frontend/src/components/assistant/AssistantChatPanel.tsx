import { useEffect, useState, type FormEvent } from "react";
import { useMutation } from "@tanstack/react-query";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Send,
  ShieldAlert,
  Trash2,
  User,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useSession, type AssistantMessageItem } from "../../context/SessionContext";
import { extractApiErrorMessage } from "../../services/apiClient";
import { sendAssistantMessage } from "../../services/assistantService";
import type { AssistantChatResponse, CitationItem, GroundingMetadata } from "../../types/assistant";
import { formatAed, formatBedrooms, formatPercent } from "../../utils/formatters";
import { DemoBadge } from "../common/DemoBadge";
import { CitationText } from "./CitationText";
import { SourceDrawer } from "./SourceDrawer";

const STARTER_QUESTIONS: readonly string[] = [
  "Why was this property recommended?",
  "Does it have metro access?",
  "Explain the rental yield.",
  "Compare the first two properties.",
  "What does the match percentage mean?",
  "Which community is suitable for family living?",
];

interface AssistantChatPanelProps {
  initialPropertyId?: string | null;
}

function GroundingStatusPill({ metadata }: { metadata: GroundingMetadata }) {
  if (metadata.abstained) {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-800">
        <ShieldAlert className="h-3 w-3" />
        Abstained (Insufficient Evidence)
      </span>
    );
  }
  if (metadata.citation_validation === "failed" || metadata.fallback_used || metadata.guard_status !== "passed") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-0.5 text-[11px] font-medium text-amber-900">
        <AlertTriangle className="h-3 w-3" />
        Deterministic Grounded Fallback
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-teal-600/30 bg-teal-600/10 px-2.5 py-0.5 text-[11px] font-medium text-teal-700">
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

  const chatMutation = useMutation<AssistantChatResponse, unknown, string>({
    mutationFn: (messageText: string) =>
      sendAssistantMessage({
        session_id: assistantSessionId,
        message: messageText,
        active_search_id: latestSearch?.search_id ?? null,
        active_property_ids: scopedPropertyIds,
      }),
    onSuccess: (response) => {
      if (response.referenced_property_ids.length > 0) {
        setScopedPropertyIds(response.referenced_property_ids);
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
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-navy-800 bg-navy-900/80 px-5 py-4">
        <div className="space-y-1">
          <p className="text-xs font-semibold tracking-wider text-gold-400 uppercase">
            Session Context
          </p>
          <p className="text-xs text-warm-200/80">
            {scopedPropertyIds.length > 0 ? (
              <>
                Active property focus:{" "}
                <span className="font-mono text-warm-50">
                  {scopedPropertyIds.join(", ")}
                </span>
              </>
            ) : (
              "No property selected yet — ask about a community, methodology, or run a property search."
            )}
          </p>
        </div>

        {assistantMessages.length > 0 && (
          <button
            type="button"
            onClick={clearAssistantMessages}
            className="inline-flex items-center gap-1.5 rounded-lg border border-navy-700 bg-navy-950 px-3 py-1.5 text-xs text-warm-200/80 transition-colors hover:border-rose-400/50 hover:text-rose-300"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear Chat
          </button>
        )}
      </div>

      <div className="rounded-2xl border border-warm-200 bg-warm-50 text-ink-900 shadow-sm">
        <div className="max-h-[560px] min-h-[320px] space-y-5 overflow-y-auto p-6">
          {assistantMessages.length === 0 && (
            <div className="space-y-4 py-6 text-center">
              <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-navy-900 text-gold-400">
                <Bot className="h-5 w-5" />
              </div>
              <div>
                <h2 className="font-display text-xl font-semibold text-ink-900">
                  Grounded AI Property Assistant
                </h2>
                <p className="mx-auto mt-1.5 max-w-xl text-xs leading-relaxed text-ink-600 sm:text-sm">
                  Every factual property claim is checked by PropMatch AI&apos;s
                  grounding guard against SQLite data and retrieved knowledge
                  chunks. Click any citation pill such as [S1] to inspect the
                  exact source.
                </p>
              </div>
              <div className="flex flex-wrap justify-center gap-2 pt-2">
                {STARTER_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => handleSend(q)}
                    className="rounded-lg border border-warm-200 bg-white px-3 py-1.5 text-xs font-medium text-ink-700 transition-colors hover:border-teal-600/50 hover:text-teal-700"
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
                <div className="flex max-w-xl items-start gap-2.5 rounded-2xl bg-navy-900 px-4 py-3 text-sm text-warm-50">
                  <User className="mt-0.5 h-4 w-4 shrink-0 text-gold-400" />
                  <p>{msg.content}</p>
                </div>
              ) : (
                <div className="w-full max-w-3xl space-y-3 rounded-2xl border border-warm-200 bg-white p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-warm-200/80 pb-2.5">
                    <div className="flex items-center gap-2">
                      <Bot className="h-4 w-4 text-teal-600" />
                      <span className="text-xs font-semibold text-ink-900">
                        AI-Generated Assistant Response
                      </span>
                      {msg.response && (
                        <span className="rounded bg-warm-100 px-2 py-0.5 font-mono text-[10px] text-ink-500 uppercase">
                          {msg.response.intent.replace("_", " ")}
                        </span>
                      )}
                    </div>

                    {msg.response && (
                      <GroundingStatusPill metadata={msg.response.grounding_metadata} />
                    )}
                  </div>

                  {msg.error ? (
                    <p role="alert" className="text-sm text-rose-700">
                      Error: {msg.error}
                    </p>
                  ) : (
                    <div className="text-sm leading-relaxed text-ink-900">
                      <CitationText
                        text={msg.content}
                        citations={msg.response?.citations ?? []}
                        onCitationClick={setSelectedCitation}
                      />
                    </div>
                  )}

                  {msg.response && msg.response.citations.length > 0 && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      <span className="text-[11px] font-medium text-ink-400">
                        Sources:
                      </span>
                      {msg.response.citations.map((cite) => (
                        <button
                          key={cite.chunk_id}
                          type="button"
                          onClick={() => setSelectedCitation(cite)}
                          className="rounded-md border border-warm-200 bg-warm-100 px-2 py-0.5 text-[11px] text-ink-700 transition-colors hover:border-teal-600/40 hover:text-teal-700"
                        >
                          <span className="font-mono font-semibold text-teal-700">
                            [{cite.source_label}]
                          </span>{" "}
                          {cite.title}
                        </button>
                      ))}
                    </div>
                  )}

                  {msg.response && msg.response.property_cards.length > 0 && (
                    <div className="space-y-2 border-t border-warm-200/80 pt-3">
                      <p className="text-[11px] font-semibold tracking-wider text-ink-500 uppercase">
                        Verified Database Property Records
                      </p>
                      <div className="grid gap-3 sm:grid-cols-2">
                        {msg.response.property_cards.map((card) => (
                          <Link
                            key={card.id}
                            to={`/properties/${encodeURIComponent(card.id)}`}
                            className="block rounded-xl border border-warm-200 bg-warm-50 p-3.5 transition-colors hover:border-teal-600/40"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <DemoBadge label="DB Record" />
                              <span className="font-mono text-[10px] text-ink-400">
                                {card.id}
                              </span>
                            </div>
                            <p className="mt-1.5 text-xs font-semibold text-ink-900">
                              {card.title}
                            </p>
                            <p className="mt-1 text-[11px] text-ink-600">
                              {card.community} · {formatBedrooms(card.bedrooms)} ·{" "}
                              {formatAed(card.price_aed)} · Yield{" "}
                              {formatPercent(card.rental_yield)}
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
                          className="rounded-lg border border-warm-200 bg-warm-100/70 px-2.5 py-1 text-[11px] font-medium text-ink-700 transition-colors hover:border-teal-600/50 hover:text-teal-700"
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
            <div className="flex justify-start">
              <div className="flex items-center gap-2.5 rounded-2xl border border-warm-200 bg-white px-4 py-3 text-xs text-ink-600">
                <span className="h-2 w-2 animate-pulse rounded-full bg-teal-600" />
                Retrieving scoped evidence and verifying grounding...
              </div>
            </div>
          )}
        </div>

        <form
          onSubmit={onFormSubmit}
          className="flex flex-col gap-3 border-t border-warm-200 bg-warm-100/60 p-4 sm:flex-row"
        >
          <label htmlFor="assistant-chat-input" className="sr-only">
            Ask the AI Property Assistant
          </label>
          <input
            id="assistant-chat-input"
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            placeholder="Ask about a property, metro distance, yield formula, or comparison..."
            className="flex-1 rounded-xl border border-warm-200 bg-white px-4 py-3 text-sm text-ink-900 placeholder:text-ink-400 focus:border-teal-600 focus:outline-none"
          />
          <button
            type="submit"
            disabled={chatMutation.isPending || !inputValue.trim()}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-navy-950 px-5 py-3 text-sm font-medium text-warm-50 transition-colors hover:bg-navy-800 disabled:cursor-not-allowed disabled:opacity-60"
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
