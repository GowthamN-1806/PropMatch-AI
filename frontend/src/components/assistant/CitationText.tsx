import { Fragment } from "react";
import type { CitationItem } from "../../types/assistant";

interface CitationTextProps {
  text: string;
  citations: CitationItem[];
  onCitationClick: (citation: CitationItem) => void;
}

const CITATION_GROUP_RE = /(\[S\d+(?:\s*,\s*S\d+)*\])/g;

export function CitationText({
  text,
  citations,
  onCitationClick,
}: CitationTextProps) {
  const byLabel = new Map<string, CitationItem>();
  for (const citation of citations) {
    byLabel.set(citation.source_label, citation);
  }

  const segments = text.split(CITATION_GROUP_RE);

  return (
    <span>
      {segments.map((segment, index) => {
        if (!segment.startsWith("[S") || !segment.endsWith("]")) {
          return <Fragment key={index}>{segment}</Fragment>;
        }

        const labels = segment
          .slice(1, -1)
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean);

        return (
          <span key={index} className="inline-flex flex-wrap items-center gap-1 align-baseline mx-0.5">
            {labels.map((label) => {
              const matched = byLabel.get(label);
              if (!matched) {
                return (
                  <span
                    key={label}
                    className="rounded border border-warm-200 bg-warm-100 px-1.5 py-0.5 font-mono text-[11px] text-ink-600"
                  >
                    [{label}]
                  </span>
                );
              }
              return (
                <button
                  key={label}
                  type="button"
                  onClick={() => onCitationClick(matched)}
                  title={`Inspect source ${matched.title}`}
                  className="inline-flex items-center rounded border border-teal-600/35 bg-teal-600/10 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-teal-700 transition-colors hover:bg-teal-600 hover:text-white"
                >
                  [{label}]
                </button>
              );
            })}
          </span>
        );
      })}
    </span>
  );
}
