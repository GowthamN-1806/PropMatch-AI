import { Layers, ShieldCheck } from "lucide-react";
import { BackendStatusCard } from "../components/BackendStatusCard";
import { PortfolioAnalyticsSection } from "../components/charts/PortfolioAnalyticsSection";

export function AboutPage() {
  return (
    <div className="space-y-10">
      <section className="rounded-2xl border border-navy-800 bg-navy-900/90 p-6 sm:p-8">
        <div className="max-w-3xl space-y-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-navy-950 px-3 py-1 text-[11px] font-medium tracking-[0.14em] text-gold-400 uppercase">
            <Layers className="h-3 w-3 text-gold-500" />
            Architecture &amp; Portfolio Analytics
          </div>
          <h1 className="font-display text-3xl font-semibold text-warm-50 sm:text-4xl">
            About PropMatch AI
          </h1>
          <p className="text-sm leading-relaxed text-warm-200/80 sm:text-base">
            PropMatch AI is a hybrid property discovery, explainable ranking,
            and grounded RAG assistant built with FastAPI, SQLAlchemy 2.0,
            SQLite, Gemini structured extraction, Sentence Transformers
            (all-MiniLM-L6-v2), dual isolated FAISS indexes (property.faiss and
            chunk.faiss), and React + TypeScript.
          </p>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-navy-700 bg-navy-950/70 p-4">
            <p className="text-xs font-semibold text-gold-400 uppercase">
              1. Deterministic Filtering
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-warm-200/75">
              Gemini extracts structured constraints validated through Pydantic
              v2 (with deterministic fallback), then SQLAlchemy applies hard
              filters before retrieval.
            </p>
          </div>
          <div className="rounded-xl border border-navy-700 bg-navy-950/70 p-4">
            <p className="text-xs font-semibold text-teal-400 uppercase">
              2. Explainable Hybrid Ranking
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-warm-200/75">
              Six normalized components (Semantic, Budget, Metro, Yield,
              Lifestyle, and &le;10% Personalization) are dynamically reweighted
              to sum to 1.0.
            </p>
          </div>
          <div className="rounded-xl border border-navy-700 bg-navy-950/70 p-4">
            <p className="text-xs font-semibold text-gold-400 uppercase">
              3. Grounded RAG Guard
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-warm-200/75">
              Separate 372-chunk FAISS retrieval, 3,000-token context packs,
              SQLite numeric slot rendering, and strict post-generation
              citation verification.
            </p>
          </div>
        </div>
      </section>

      <PortfolioAnalyticsSection />

      <section className="space-y-4">
        <div className="flex items-center gap-2 text-xs font-semibold tracking-wider text-gold-400 uppercase">
          <ShieldCheck className="h-4 w-4" />
          Live Backend Connectivity
        </div>
        <BackendStatusCard />
      </section>
    </div>
  );
}
