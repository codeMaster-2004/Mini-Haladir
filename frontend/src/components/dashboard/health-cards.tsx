import { cn, formatPct, formatUsd } from "@/lib/utils";
import type { CanonicalState } from "@/lib/types";

export function HealthCards({ state }: { state: CanonicalState }) {
  const items = [
    { label: "Orders remaining", value: state.health.orders_remaining.toLocaleString(), hint: "Open work in current window" },
    {
      label: "Orders at SLA risk",
      value: state.health.orders_at_sla_risk.toLocaleString(),
      hint: "Due within 120 minutes",
      tone: state.health.orders_at_sla_risk > 80 ? "bad" : "ok",
    },
    { label: "Active workers", value: String(state.health.active_workers), hint: "On shift and assigned" },
    {
      label: "Labor utilization",
      value: formatPct(state.health.labor_utilization * 100, 0),
      hint: "Assigned / available",
    },
    {
      label: "Estimated fulfillment cost",
      value: formatUsd(state.health.estimated_fulfillment_cost).replace("+", ""),
      hint: "Labor in the planning horizon",
    },
    {
      label: "On-time fulfillment probability",
      value: formatPct(state.health.on_time_fulfillment_probability * 100),
      hint: "From the current labor plan",
      tone: state.health.on_time_fulfillment_probability < 0.9 ? "bad" : "ok",
    },
  ];

  return (
    <section>
      <SectionKicker>What is happening</SectionKicker>
      <div className="mt-3 grid grid-cols-2 gap-3 xl:grid-cols-6">
        {items.map((item) => (
          <article key={item.label} className="rounded-lg border border-line bg-ink-900/80 p-3 shadow-panel">
            <div className="text-[10px] uppercase tracking-[0.16em] text-mist">{item.label}</div>
            <div
              className={cn(
                "mt-2 font-mono text-2xl tracking-tight",
                item.tone === "bad" ? "text-rose-400" : item.tone === "ok" ? "text-emerald-400" : "text-zinc-100",
              )}
            >
              {item.value}
            </div>
            <div className="mt-1 text-[11px] text-mist">{item.hint}</div>
          </article>
        ))}
      </div>
    </section>
  );
}

export function SectionKicker({ children }: { children: React.ReactNode }) {
  return <div className="text-[11px] uppercase tracking-[0.22em] text-mist">{children}</div>;
}
