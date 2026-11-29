import { Layers, ShieldCheck } from "lucide-react";
import { BackendStatusCard } from "../components/BackendStatusCard";
import { PortfolioAnalyticsSection } from "../components/charts/PortfolioAnalyticsSection";

export function AboutPage() {
  return (
    <div className="space-y-10">
      <section className="rounded-2xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8">
        <div className="max-w-3xl space-y-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3 py-1 text-[11px] font-semibold tracking-wider text-gold-600 dark:text-gold-400 uppercase">
            <Layers className="h-3.5 w-3.5 text-gold-500" />
            Architecture &amp; Portfolio Analytics
          </div>
          <h1 className="font-display text-3xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-4xl">
            About PropMatch AI
          </h1>
          <p className="text-sm leading-relaxed text-[var(--color-text-body)] sm:text-base">
            PropMatch AI is a dual-purpose AI property discovery, explainable ranking,
            and grounded RAG assistant for Dubai Buy and Rent real estate. Built with
            FastAPI, SQLAlchemy 2.0, SQLite, Gemini structured extraction, Sentence Transformers
            (all-MiniLM-L6-v2), dual isolated FAISS indexes (property.faiss and chunk.faiss),
            and a modern minimal luxury React + TypeScript interface.
          </p>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70 p-4">
            <p className="text-xs font-semibold text-forest-700 dark:text-gold-400 uppercase">
              1. Deterministic Filtering
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--color-text-body)]">
              Gemini extracts structured Buy and Rent constraints validated through Pydantic
              v2 (with deterministic fallback), then SQLAlchemy applies purpose-isolated hard
              filters before retrieval.
            </p>
          </div>
          <div className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70 p-4">
            <p className="text-xs font-semibold text-forest-700 dark:text-emerald-400 uppercase">
              2. Explainable Hybrid Ranking
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--color-text-body)]">
              Purpose-specific normalized scoring components (Semantic, Budget/Rent, Metro,
              Yield/Lease, Lifestyle, and &le;10% Personalization) are dynamically reweighted
              to sum to 1.0 with grounded explanations.
            </p>
          </div>
          <div className="rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)]/70 p-4">
            <p className="text-xs font-semibold text-forest-700 dark:text-gold-400 uppercase">
              3. Grounded RAG Guard
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-[var(--color-text-body)]">
              Dual-purpose 672-chunk FAISS retrieval, 3,000-token context packs,
              SQLite numeric slot rendering, and strict post-generation citation verification.
            </p>
          </div>
        </div>
      </section>

      <PortfolioAnalyticsSection />

      <section className="space-y-4">
        <div className="flex items-center gap-2 text-xs font-semibold tracking-wider text-forest-700 dark:text-gold-400 uppercase">
          <ShieldCheck className="h-4 w-4" />
          Live Backend Connectivity
        </div>
        <BackendStatusCard />
      </section>
    </div>
  );
}
