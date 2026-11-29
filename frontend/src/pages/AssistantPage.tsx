import { Bot, Building, KeyRound } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { AssistantChatPanel } from "../components/assistant/AssistantChatPanel";
import { useSession } from "../context/SessionContext";
import { cn } from "../utils/cn";

export function AssistantPage() {
  const [searchParams] = useSearchParams();
  const initialPropertyId = searchParams.get("propertyId");
  const { activePurpose, setActivePurpose } = useSession();

  const isRent = activePurpose === "rent";

  return (
    <div className="space-y-8">
      {/* Editorial Header */}
      <section className="rounded-3xl border border-[var(--color-border-card)] bg-[var(--color-bg-card)] p-6 shadow-sm sm:p-8 lg:p-10">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-end sm:justify-between">
          <div className="max-w-3xl space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-gold-500/10 px-3.5 py-1 text-sm font-medium text-gold-600 dark:text-gold-400">
              <Bot className="h-4 w-4 text-gold-500" />
              Property Concierge
            </div>
            <h1 className="font-display text-4xl font-bold tracking-tight text-[var(--color-text-title)] sm:text-[48px] sm:leading-[1.12]">
              AI Property Assistant
            </h1>
            <p className="text-[17px] leading-relaxed text-[var(--color-text-body)]">
              Ask questions about Dubai homes for sale or rent, lease terms,
              payment schedules, neighborhoods, or side-by-side comparisons.
              Every answer includes inspectable source references.
            </p>
          </div>

          {/* Mode Switcher */}
          <div className="flex shrink-0 items-center self-start rounded-xl border border-[var(--color-border-card)] bg-[var(--color-bg-canvas)] p-1.5 sm:self-auto">
            <button
              type="button"
              onClick={() => setActivePurpose("buy")}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-[15px] font-semibold transition-all",
                !isRent
                  ? "bg-terracotta-500 text-white shadow-xs"
                  : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
              )}
            >
              <Building className="h-4 w-4" />
              Buy Scope
            </button>
            <button
              type="button"
              onClick={() => setActivePurpose("rent")}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg px-4 py-2 text-[15px] font-semibold transition-all",
                isRent
                  ? "bg-forest-800 text-white shadow-xs"
                  : "text-[var(--color-text-body)] hover:text-[var(--color-text-title)]",
              )}
            >
              <KeyRound className="h-4 w-4" />
              Rent Scope
            </button>
          </div>
        </div>
      </section>

      <AssistantChatPanel initialPropertyId={initialPropertyId} />
    </div>
  );
}
