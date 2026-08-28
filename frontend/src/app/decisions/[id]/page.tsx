"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { SectionKicker } from "@/components/dashboard/health-cards";

export default function DecisionDetailPage() {
  const params = useParams<{ id: string }>();
  const { data, isLoading, error } = useQuery({
    queryKey: ["decision", params.id],
    queryFn: () => api.decision(params.id),
    enabled: Boolean(params.id),
  });

  if (isLoading) return <div className="text-sm text-mist">Loading decision…</div>;
  if (error || !data) return <div className="text-sm text-mist">Decision not found.</div>;

  const payload = data.payload;
  const explanation = payload.explanation as { narrative?: string } | undefined;
  const expected = payload.expected_outcome as Record<string, unknown> | undefined;
  const actual = payload.actual_outcome as Record<string, unknown> | undefined;
  const overrides = payload.overrides as Array<{ label: string }> | undefined;

  return (
    <div className="space-y-5">
      <div>
        <div className="text-[11px] uppercase tracking-[0.22em] text-sand">Decision</div>
        <h1 className="mt-1 text-2xl capitalize text-zinc-50">{data.action}</h1>
        <div className="mt-1 font-mono text-xs text-mist">{data.created_at}</div>
      </div>
      <Grid>
        <Block title="Reason" body={explanation?.narrative ?? "Optimizer recommendation recorded."} />
        <Block title="Expected outcome" body={JSON.stringify(expected, null, 2)} mono />
        <Block title="Actual outcome" body={JSON.stringify(actual, null, 2)} mono />
        <Block
          title="Overrides"
          body={overrides?.length ? overrides.map((item) => item.label).join("\n") : "None"}
        />
      </Grid>
      <div className="rounded-lg border border-line bg-ink-900/80 p-4 text-sm text-mist">
        <SectionKicker>Disruption</SectionKicker>
        <p className="mt-2 text-zinc-200">{data.disruption_summary}</p>
        <p className="mt-2">
          Late orders {data.expected_late} expected · {data.actual_late} realized · SLA {data.expected_sla}% → {data.actual_sla}%
        </p>
      </div>
    </div>
  );
}

function Grid({ children }: { children: React.ReactNode }) {
  return <div className="grid gap-4 md:grid-cols-2">{children}</div>;
}

function Block({ title, body, mono = false }: { title: string; body: string; mono?: boolean }) {
  return (
    <section className="rounded-lg border border-line bg-ink-900/80 p-4">
      <div className="text-[11px] uppercase tracking-[0.16em] text-mist">{title}</div>
      <pre className={`mt-3 whitespace-pre-wrap text-sm text-zinc-200 ${mono ? "font-mono text-[12px]" : ""}`}>{body}</pre>
    </section>
  );
}
