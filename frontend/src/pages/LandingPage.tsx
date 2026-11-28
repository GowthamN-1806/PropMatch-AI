import { BackendStatusCard } from "../components/BackendStatusCard";

export function LandingPage() {
  return (
    <div className="space-y-12">
      <div className="max-w-3xl space-y-5">
        <div className="inline-flex items-center gap-2.5 rounded-full border border-gold-500/30 bg-navy-900 px-3.5 py-1.5 text-xs font-medium tracking-[0.14em] text-gold-400 uppercase">
          <span className="h-1.5 w-1.5 rounded-full bg-gold-500" />
          Platform Foundation Ready
        </div>

        <h1 className="font-display text-4xl font-semibold tracking-tight text-warm-50 sm:text-5xl">
          PropMatch AI
        </h1>

        <p className="text-lg leading-relaxed text-warm-200/85 sm:text-xl">
          AI-Powered Property Discovery &amp; Recommendation Engine
        </p>

        <p className="max-w-2xl text-sm leading-relaxed text-warm-200/65 sm:text-base">
          Core full-stack workspace initialized with a modular FastAPI backend,
          SQLite persistence layer, and React + TypeScript client. Live service
          telemetry is verified below against the API health endpoint.
        </p>
      </div>

      <BackendStatusCard />
    </div>
  );
}
