import { Search, Sparkles } from "lucide-react";
import type { FormEvent } from "react";

export const EXAMPLE_SEARCH_PROMPTS: readonly string[] = [
  "Quiet 2BHK apartment in Dubai Marina under AED 1.5M.",
  "Family villa in Arabian Ranches near parks.",
  "Investment property with good rental yield.",
  "Apartment close to metro with waterfront lifestyle.",
];

interface SearchPromptBarProps {
  query: string;
  onQueryChange: (value: string) => void;
  onSubmit: (queryToRun: string) => void;
  isLoading: boolean;
}

export function SearchPromptBar({
  query,
  onQueryChange,
  onSubmit,
  isLoading,
}: SearchPromptBarProps) {
  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = query.trim();
    if (trimmed && !isLoading) {
      onSubmit(trimmed);
    }
  };

  return (
    <section className="rounded-2xl border border-navy-800 bg-navy-900/90 p-6 shadow-sm sm:p-8">
      <div className="max-w-3xl space-y-3">
        <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-navy-950 px-3 py-1 text-[11px] font-medium tracking-[0.14em] text-gold-400 uppercase">
          <Sparkles className="h-3 w-3 text-gold-500" />
          Hybrid AI Property Discovery
        </div>
        <h1 className="font-display text-3xl font-semibold tracking-tight text-warm-50 sm:text-4xl">
          Find a property that fits your lifestyle.
        </h1>
        <p className="text-sm leading-relaxed text-warm-200/80 sm:text-base">
          Describe what you&apos;re looking for. PropMatch AI will understand your
          preferences and discover matching properties.
        </p>
      </div>

      <form onSubmit={handleFormSubmit} className="mt-6 space-y-4">
        <div className="flex flex-col gap-3 sm:flex-row">
          <label htmlFor="property-search-input" className="sr-only">
            Describe your ideal property
          </label>
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-4 h-4 w-4 -translate-y-1/2 text-ink-400" />
            <input
              id="property-search-input"
              type="text"
              value={query}
              onChange={(e) => onQueryChange(e.target.value)}
              placeholder="e.g., Quiet 2BHK apartment in Dubai Marina under AED 1.5M near metro..."
              className="w-full rounded-xl border border-warm-200 bg-warm-50 py-3.5 pr-4 pl-11 text-sm text-ink-900 placeholder:text-ink-400 focus:border-gold-500 focus:outline-none sm:text-base"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading || !query.trim()}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-gold-500 px-6 py-3.5 text-sm font-semibold text-navy-950 transition-colors hover:bg-gold-400 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <Search className="h-4 w-4" />
            {isLoading ? "Searching..." : "Search Properties"}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-warm-200/60">
            Example prompts:
          </span>
          {EXAMPLE_SEARCH_PROMPTS.map((prompt) => (
            <button
              key={prompt}
              type="button"
              disabled={isLoading}
              onClick={() => {
                onQueryChange(prompt);
                onSubmit(prompt);
              }}
              className="rounded-lg border border-navy-700 bg-navy-950/70 px-3 py-1.5 text-left text-xs text-warm-200/85 transition-colors hover:border-gold-500/50 hover:text-gold-400 disabled:opacity-60"
            >
              {prompt}
            </button>
          ))}
        </div>
      </form>
    </section>
  );
}
