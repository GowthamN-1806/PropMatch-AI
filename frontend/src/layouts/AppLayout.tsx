import { useState, type ReactNode } from "react";
import { Menu, ShieldCheck, X } from "lucide-react";
import { Link, NavLink } from "react-router-dom";
import { StatusBadge } from "../components/StatusBadge";
import { useSession } from "../context/SessionContext";
import { useHealthCheck } from "../hooks/useHealthCheck";
import { cn } from "../utils/cn";

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const { isLoading, isError } = useHealthCheck();
  const { userId, isInitializingUser, comparisonIds } = useSession();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navItems = [
    { to: "/", label: "Discover", end: true },
    { to: "/recommendations", label: "My Recommendations", end: false },
    {
      to: "/compare",
      label:
        comparisonIds.length > 0
          ? `Compare Properties (${comparisonIds.length})`
          : "Compare Properties",
      end: false,
    },
    { to: "/assistant", label: "AI Property Assistant", end: false },
    { to: "/about", label: "About PropMatch AI", end: false },
  ];

  const shortUserId = userId ? `${userId.slice(0, 8)}...` : isInitializingUser ? "Initializing" : "Offline";

  return (
    <div className="flex min-h-screen flex-col bg-navy-950 text-warm-50">
      <header className="sticky top-0 z-40 border-b border-navy-800 bg-navy-950/95 backdrop-blur-sm">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-4 sm:px-6 lg:px-8">
          <Link
            to="/"
            onClick={() => setMobileMenuOpen(false)}
            className="flex items-center gap-3 text-warm-50 transition-opacity hover:opacity-90"
          >
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-gold-500/45 bg-navy-900 text-sm font-semibold tracking-wider text-gold-500">
              PM
            </span>
            <div>
              <span className="block whitespace-nowrap text-base font-semibold tracking-tight text-warm-50">
                PropMatch AI
              </span>
              <span className="block whitespace-nowrap text-[10px] tracking-[0.15em] text-warm-200/60 uppercase">
                Dubai Property Intelligence
              </span>
            </div>
          </Link>

          <nav
            aria-label="Primary Navigation"
            className="hidden items-center gap-1 lg:flex"
          >
            {navItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  cn(
                    "whitespace-nowrap rounded-lg px-2.5 py-2 text-xs font-medium tracking-wide transition-colors duration-150",
                    isActive
                      ? "bg-navy-800 text-gold-400"
                      : "text-warm-200/80 hover:bg-navy-900 hover:text-warm-50",
                  )
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="flex shrink-0 items-center gap-2.5">
            <span
              title={userId ? `Anonymous Session: ${userId}` : "Anonymous Session"}
              className="hidden whitespace-nowrap items-center gap-1.5 rounded-full border border-navy-700 bg-navy-900 px-3 py-1 font-mono text-[11px] text-warm-200/80 sm:inline-flex"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-gold-500" />
              {shortUserId}
            </span>
            <StatusBadge isLoading={isLoading} isError={isError} />

            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
              className="inline-flex items-center justify-center rounded-lg border border-navy-700 bg-navy-900 p-2 text-warm-50 lg:hidden"
            >
              {mobileMenuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="border-t border-navy-800 bg-navy-950 px-4 py-3 lg:hidden">
            <nav aria-label="Mobile Navigation" className="flex flex-col gap-1">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileMenuOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      "rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                      isActive
                        ? "bg-navy-800 text-gold-400"
                        : "text-warm-200/80 hover:bg-navy-900 hover:text-warm-50",
                    )
                  }
                >
                  {item.label}
                </NavLink>
              ))}
            </nav>
            <p className="mt-3 border-t border-navy-800 pt-2.5 font-mono text-[11px] text-warm-200/65">
              Anonymous Session: {shortUserId}
            </p>
          </div>
        )}
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 sm:py-10 lg:px-8">
        {children}
      </main>

      <footer className="border-t border-navy-800/90 bg-navy-950">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-2 px-4 py-5 text-xs text-warm-200/60 sm:flex-row sm:items-center sm:px-6 lg:px-8">
          <span>
            PropMatch AI · Synthetic Demo Dataset (150 properties) — Not
            official brokerage or investment advice.
          </span>
          <span>FastAPI · SQLAlchemy · FAISS · Gemini · React</span>
        </div>
      </footer>
    </div>
  );
}
