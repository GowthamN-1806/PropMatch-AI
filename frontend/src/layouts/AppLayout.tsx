import { useState, type ReactNode } from "react";
import { Menu, UserCheck, UserCircle2, X } from "lucide-react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { StatusBadge } from "../components/StatusBadge";
import { ThemeToggle } from "../components/common/ThemeToggle";
import { useAuth } from "../context/AuthContext";
import { useSession } from "../context/SessionContext";
import { useHealthCheck } from "../hooks/useHealthCheck";
import { cn } from "../utils/cn";

interface AppLayoutProps {
  children: ReactNode;
}

export function AppLayout({ children }: AppLayoutProps) {
  const { isLoading, isError } = useHealthCheck();
  const { isAuthenticated, customer } = useAuth();
  const { comparisonIds, savedPropertyIds, setActivePurpose } = useSession();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();

  const searchParams = new URLSearchParams(location.search);
  const currentSearchPurpose = searchParams.get("purpose");

  const navItems = [
    { to: "/", label: "Discover", end: true },
    {
      to: "/search?purpose=buy",
      label: "Buy",
      end: false,
      isCustomActive: location.pathname === "/search" && currentSearchPurpose === "buy",
      onClick: () => setActivePurpose("buy"),
    },
    {
      to: "/search?purpose=rent",
      label: "Rent",
      end: false,
      isCustomActive: location.pathname === "/search" && currentSearchPurpose === "rent",
      onClick: () => setActivePurpose("rent"),
    },
    { to: "/recommendations", label: "Recommendations", end: false },
    {
      to: "/saved",
      label: savedPropertyIds.length > 0 ? `Saved (${savedPropertyIds.length})` : "Saved",
      end: false,
    },
    {
      to: "/compare",
      label: comparisonIds.length > 0 ? `Compare (${comparisonIds.length})` : "Compare",
      end: false,
    },
    { to: "/assistant", label: "AI Assistant", end: false },
  ];

  return (
    <div className="flex min-h-screen flex-col overflow-x-hidden bg-[var(--color-bg-canvas)] text-[var(--color-text-body)] transition-colors duration-200">
      {/* Minimal Luxury Navigation Header */}
      <header className="sticky top-0 z-40 border-b border-[var(--color-border-card)] bg-[var(--color-bg-card)]/95 backdrop-blur-md">
        <div className="flex w-full max-w-none items-center justify-between gap-4 px-4 py-4 sm:px-8 lg:px-12 xl:px-16">
          {/* Brand Logo */}
          <Link
            to="/"
            onClick={() => setMobileMenuOpen(false)}
            className="flex min-w-0 items-center gap-3 text-[var(--color-text-title)] transition-opacity hover:opacity-90"
          >
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-forest-800 font-display text-base font-bold tracking-wider text-warm-50 shadow-xs dark:bg-forest-900">
              PM
            </span>
            <div className="min-w-0">
              <span className="block truncate font-display text-xl font-bold tracking-tight text-[var(--color-text-title)]">
                PropMatch AI
              </span>
              <span className="hidden whitespace-nowrap text-[11px] font-medium tracking-[0.16em] text-[var(--color-text-subtle)] uppercase sm:block">
                Dubai Real Estate
              </span>
            </div>
          </Link>

          {/* Primary Navigation (Desktop) */}
          <nav
            aria-label="Primary Navigation"
            className="hidden items-center gap-1.5 lg:flex"
          >
            {navItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={item.onClick}
                className={({ isActive }) => {
                  const active =
                    item.isCustomActive !== undefined ? item.isCustomActive : isActive;
                  return cn(
                    "whitespace-nowrap rounded-xl px-4 py-2 text-[15px] font-medium transition-colors",
                    active
                      ? "bg-forest-800 text-white shadow-xs dark:bg-forest-700"
                      : "text-[var(--color-text-body)] hover:bg-[var(--color-border-card)]/40 hover:text-[var(--color-text-title)]",
                  );
                }}
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          {/* Right Utilities */}
          <div className="flex shrink-0 items-center gap-3">
            <Link
              to={isAuthenticated ? "/account" : "/signin"}
              className="hidden items-center gap-2 rounded-full border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] px-4 py-2 text-sm font-medium text-[var(--color-text-title)] transition-colors hover:border-forest-800 sm:inline-flex"
            >
              {isAuthenticated ? (
                <>
                  <UserCheck className="h-4 w-4 text-forest-800 dark:text-gold-400" />
                  <span className="max-w-[140px] truncate">
                    {customer?.display_name || customer?.email || "Account"}
                  </span>
                </>
              ) : (
                <>
                  <UserCircle2 className="h-4 w-4" />
                  <span>Sign In</span>
                </>
              )}
            </Link>

            <ThemeToggle />

            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-label="Toggle navigation menu"
              aria-expanded={mobileMenuOpen}
              className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] text-[var(--color-text-title)] lg:hidden"
            >
              {mobileMenuOpen ? (
                <X className="h-5 w-5" />
              ) : (
                <Menu className="h-5 w-5" />
              )}
            </button>
          </div>
        </div>

        {/* Mobile Navigation Drawer */}
        {mobileMenuOpen && (
          <div className="border-t border-[var(--color-border-card)] bg-[var(--color-bg-card)] px-4 py-4 sm:px-8 lg:hidden">
            <nav aria-label="Mobile Navigation" className="flex flex-col gap-1.5">
              {navItems.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => {
                    item.onClick?.();
                    setMobileMenuOpen(false);
                  }}
                  className={({ isActive }) => {
                    const active =
                      item.isCustomActive !== undefined ? item.isCustomActive : isActive;
                    return cn(
                      "rounded-xl px-4 py-3 text-base font-medium transition-colors",
                      active
                        ? "bg-forest-800 text-white"
                        : "text-[var(--color-text-body)] hover:bg-[var(--color-border-card)]/40 hover:text-[var(--color-text-title)]",
                    );
                  }}
                >
                  {item.label}
                </NavLink>
              ))}
              <NavLink
                to={isAuthenticated ? "/account" : "/signin"}
                onClick={() => setMobileMenuOpen(false)}
                className="rounded-xl px-4 py-3 text-base font-medium text-[var(--color-text-body)] hover:bg-[var(--color-border-card)]/40 hover:text-[var(--color-text-title)]"
              >
                {isAuthenticated ? "Account & Email Preferences" : "Sign In"}
              </NavLink>
            </nav>
          </div>
        )}
      </header>

      {/* Main Content (Full Width) */}
      <main className="w-full max-w-none flex-1 px-4 py-8 sm:px-8 sm:py-10 lg:px-12 xl:px-16">
        {children}
      </main>

      {/* Clean Editorial Footer */}
      <footer className="border-t border-[var(--color-border-card)] bg-[var(--color-bg-card)]/60">
        <div className="flex w-full max-w-none flex-col items-start justify-between gap-4 px-4 py-8 text-sm text-[var(--color-text-subtle)] sm:flex-row sm:items-center sm:px-8 lg:px-12 xl:px-16">
          <div className="space-y-1">
            <p className="font-display text-base font-semibold text-[var(--color-text-title)]">
              PropMatch AI — Curated Dubai Homes for Sale &amp; Rent
            </p>
            <p className="text-sm text-[var(--color-text-subtle)]">
              Demonstration marketplace featuring 300 curated Dubai properties (150 Buy · 150 Rent).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-4">
            <Link
              to="/about"
              className="text-sm font-medium text-[var(--color-text-body)] hover:text-forest-800 dark:hover:text-gold-400"
            >
              Platform &amp; Analytics
            </Link>
            <StatusBadge isLoading={isLoading} isError={isError} />
          </div>
        </div>
      </footer>
    </div>
  );
}
