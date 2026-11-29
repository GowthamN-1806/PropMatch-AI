import { useQuery } from "@tanstack/react-query";
import { BookOpen, Building2, MapPin, X } from "lucide-react";
import { Link } from "react-router-dom";
import { extractApiErrorMessage } from "../../services/apiClient";
import { getChunkSource } from "../../services/assistantService";
import type { CitationItem } from "../../types/assistant";
import { ErrorAlert } from "../common/ErrorAlert";

interface SourceDrawerProps {
  citation: CitationItem | null;
  sessionId: string;
  onClose: () => void;
}

export function SourceDrawer({
  citation,
  sessionId,
  onClose,
}: SourceDrawerProps) {
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["assistant-source", citation?.chunk_id, sessionId],
    queryFn: () => getChunkSource(citation!.chunk_id, sessionId),
    enabled: Boolean(citation?.chunk_id),
  });

  if (!citation) {
    return null;
  }

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-navy-950/75 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Evidence Source Inspection"
    >
      <div className="flex h-full w-full max-w-lg flex-col border-l border-warm-200 bg-warm-50 text-ink-900 shadow-2xl">
        <div className="flex items-start justify-between gap-4 border-b border-warm-200 px-6 py-5">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded bg-teal-600 px-2 py-0.5 font-mono text-xs font-semibold text-white">
                {citation.source_label}
              </span>
              <span className="rounded-full border border-warm-200 bg-warm-100 px-2.5 py-0.5 text-[11px] font-medium text-ink-600 uppercase">
                {citation.source_type.replace("_", " ")}
              </span>
            </div>
            <h2 className="mt-2 font-display text-xl font-semibold text-ink-900">
              {data?.title ?? citation.title}
            </h2>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close source drawer"
            className="rounded-lg border border-warm-200 bg-white p-2 text-ink-600 transition-colors hover:bg-warm-100 hover:text-ink-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {isLoading && (
            <div className="space-y-3 animate-pulse">
              <div className="h-4 w-1/2 rounded bg-warm-200" />
              <div className="h-32 rounded-xl bg-warm-200/70" />
            </div>
          )}

          {isError && (
            <ErrorAlert
              title="Unable to load source chunk"
              message={extractApiErrorMessage(error)}
              onRetry={() => void refetch()}
            />
          )}

          {data && (
            <>
              <div className="flex flex-wrap gap-2 text-xs text-ink-700">
                <span className="inline-flex items-center gap-1.5 rounded-lg border border-warm-200 bg-white px-3 py-1.5 font-mono text-[11px]">
                  <BookOpen className="h-3.5 w-3.5 text-teal-600" />
                  {data.chunk_id}
                </span>
                {data.community && (
                  <span className="inline-flex items-center gap-1.5 rounded-lg border border-warm-200 bg-white px-3 py-1.5">
                    <MapPin className="h-3.5 w-3.5 text-gold-500" />
                    {data.community}
                  </span>
                )}
                {data.property_id && (
                  <Link
                    to={`/properties/${encodeURIComponent(data.property_id)}`}
                    onClick={onClose}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-teal-600/35 bg-teal-600/10 px-3 py-1.5 font-medium text-teal-700 hover:bg-teal-600/20"
                  >
                    <Building2 className="h-3.5 w-3.5" />
                    View {data.property_id}
                  </Link>
                )}
              </div>

              <div className="rounded-xl border border-warm-200 bg-white p-5">
                <p className="text-[11px] font-semibold tracking-wider text-ink-400 uppercase">
                  Exact Retrieved Knowledge Chunk
                </p>
                <p className="mt-3 text-sm leading-relaxed text-ink-900">
                  {data.content}
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-500">
                <span>Cosine similarity: {citation.cosine_similarity.toFixed(4)}</span>
                <span>
                  ~{data.token_estimate} tokens · Dataset v{data.dataset_version}
                </span>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
