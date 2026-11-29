import { Bot } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { AssistantChatPanel } from "../components/assistant/AssistantChatPanel";

export function AssistantPage() {
  const [searchParams] = useSearchParams();
  const initialPropertyId = searchParams.get("propertyId");

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border border-navy-800 bg-navy-900/90 p-6 sm:p-8">
        <div className="max-w-3xl space-y-2.5">
          <div className="inline-flex items-center gap-2 rounded-full border border-gold-500/30 bg-navy-950 px-3 py-1 text-[11px] font-medium tracking-[0.14em] text-gold-400 uppercase">
            <Bot className="h-3 w-3 text-gold-500" />
            Grounded RAG Conversational Assistant
          </div>
          <h1 className="font-display text-3xl font-semibold text-warm-50">
            AI Property Assistant
          </h1>
          <p className="text-sm leading-relaxed text-warm-200/80">
            Ask questions about specific properties, Dubai communities,
            comparisons, or PropMatch AI&apos;s ranking and rental yield
            methodology. All numerical claims are slot-verified against SQLite
            and linked to inspectable citations.
          </p>
        </div>
      </section>

      <AssistantChatPanel initialPropertyId={initialPropertyId} />
    </div>
  );
}
