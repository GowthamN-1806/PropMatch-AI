import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { StatusBadge } from "../components/StatusBadge";
import { useHealthCheck } from "../hooks/useHealthCheck";

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const { isLoading, isError } = useHealthCheck();

  return (
    <div className="flex min-h-screen flex-col bg-navy-950 text-warm-50">
      <header className="border-b border-navy-800 bg-navy-950/95">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-5 sm:px-8">
          <Link
            to="/"
            className="group flex items-center gap-3 text-warm-50 transition-opacity hover:opacity-90"
          >
            <span className="flex h-9 w-9 items-center justify-center rounded-lg border border-gold-500/40 bg-navy-900 text-sm font-semibold tracking-wider text-gold-500">
              PM
            </span>
            <div>
              <span className="block text-base font-semibold tracking-tight text-warm-50">
                PropMatch AI
              </span>
              <span className="block text-[11px] tracking-[0.14em] text-warm-200/60 uppercase">
                Property Intelligence
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-4">
            <span className="hidden text-xs font-medium tracking-wide text-warm-200/65 sm:inline">
              Phase 1 · Foundation
            </span>
            <StatusBadge isLoading={isLoading} isError={isError} />
          </div>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col justify-center px-6 py-14 sm:px-8 sm:py-20">
        {children}
      </main>

      <footer className="border-t border-navy-800/80">
        <div className="mx-auto flex max-w-5xl flex-col items-start justify-between gap-2 px-6 py-5 text-xs text-warm-200/55 sm:flex-row sm:items-center sm:px-8">
          <span>PropMatch AI · Hybrid Property Discovery Platform</span>
          <span>FastAPI · SQLAlchemy 2.0 · React · TypeScript</span>
        </div>
      </footer>
    </div>
  );
}
