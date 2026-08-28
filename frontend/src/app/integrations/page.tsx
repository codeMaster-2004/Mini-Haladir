"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { SectionKicker } from "@/components/dashboard/health-cards";

export default function IntegrationsPage() {
  const { data, isLoading } = useQuery({ queryKey: ["integrations"], queryFn: api.integrations });

  return (
    <div className="space-y-5">
      <div>
        <div className="text-[11px] uppercase tracking-[0.22em] text-sand">Integration Layer</div>
        <h1 className="mt-1 text-2xl text-zinc-50">Fragmented sources, one operational model</h1>
        <p className="mt-2 max-w-3xl text-sm text-mist">{data?.note}</p>
      </div>
      {isLoading ? <p className="text-sm text-mist">Connecting…</p> : null}
      <SectionKicker>Source systems</SectionKicker>
      <div className="grid gap-3 md:grid-cols-4">
        {(data?.sources ?? []).map((source) => (
          <article key={String(source.system)} className="rounded-lg border border-line bg-ink-900/80 p-4">
            <div className="flex items-center justify-between">
              <div className="text-sm text-zinc-100">{String(source.system)}</div>
              <span className="text-[11px] uppercase tracking-[0.16em] text-emerald-400">Connected</span>
            </div>
            <pre className="mt-3 overflow-auto font-mono text-[11px] text-mist">
              {JSON.stringify(
                Object.fromEntries(Object.entries(source).filter(([key]) => key !== "zones" && key !== "forecasts" && key !== "events")),
                null,
                2,
              )}
            </pre>
          </article>
        ))}
      </div>
      <section className="rounded-lg border border-line bg-ink-900/80 p-4">
        <SectionKicker>Normalized operational graph</SectionKicker>
        <p className="mt-2 text-sm text-mist">
          WMS, labor, planning, and the event stream stay independent. Ingestion writes a canonical graph of warehouse,
          zones, workers, waves, order batches, and constraints. The optimizer and this UI read that same graph.
        </p>
        <div className="mt-4 font-mono text-xs leading-6 text-zinc-400">
          Source systems → ingestion → canonical operational model → optimization engine → recommendation → human override →
          feedback loop
        </div>
      </section>
    </div>
  );
}
