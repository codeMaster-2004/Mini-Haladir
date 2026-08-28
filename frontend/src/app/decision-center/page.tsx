"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import type { AssignmentPlan, Explanation, OptimizationResult } from "@/lib/types";
import { formatPct, formatUsd, zoneCode } from "@/lib/utils";
import { SectionKicker } from "@/components/dashboard/health-cards";

const STAGES = [
  "Analyzing operational graph",
  "Evaluating constraints",
  "Generating feasible plans",
  "Optimizing objective",
  "Decision ready",
];

export default function DecisionCenterPage() {
  const queryClient = useQueryClient();
  const { data: state } = useQuery({ queryKey: ["state"], queryFn: api.state });
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [impact, setImpact] = useState<string | null>(null);
  const [stage, setStage] = useState<string | null>(null);
  const [auditOpen, setAuditOpen] = useState(false);

  const optimize = useMutation({
    mutationFn: async () => {
      for (const item of STAGES.slice(0, 4)) {
        setStage(item);
        await new Promise((resolve) => setTimeout(resolve, 240));
      }
      setStage("Decision ready");
      return api.optimize();
    },
    onSuccess: async (payload) => {
      setExplanation(payload.explanation);
      setImpact(null);
      await queryClient.invalidateQueries({ queryKey: ["state"] });
      setStage(null);
    },
    onError: () => setStage(null),
  });

  const override = useMutation({
    mutationFn: () =>
      api.override({
        type: "no_move_from_zone",
        zone_id: "zone-b",
        label: "Do not move workers from Zone B",
      }),
    onSuccess: async (payload) => {
      setExplanation(payload.explanation);
      setImpact(payload.impact);
      await queryClient.invalidateQueries({ queryKey: ["state"] });
    },
  });

  const accept = useMutation({
    mutationFn: () => api.accept(state?.overrides.length ? "overridden" : "accepted"),
    onSuccess: () => queryClient.invalidateQueries(),
  });

  const result: OptimizationResult | null = state?.recommended ?? null;
  const current = result?.current_plan ?? state?.current_plan;
  const recommended = result?.plan;
  const shownExplanation = explanation ?? state?.explanation ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[11px] uppercase tracking-[0.22em] text-sand">Decision Center</div>
          <h1 className="mt-1 text-2xl text-zinc-50">Current plan vs recommended plan</h1>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => optimize.mutate()}
            className="rounded-md border border-sand/40 bg-sand/15 px-3 py-2 text-sm text-sand"
          >
            Generate decision
          </button>
          <button
            type="button"
            onClick={() => override.mutate()}
            className="rounded-md border border-line bg-ink-800 px-3 py-2 text-sm"
          >
            Do not move Zone B
          </button>
          <button
            type="button"
            onClick={() => accept.mutate()}
            disabled={!result}
            className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300 disabled:opacity-40"
          >
            Accept decision
          </button>
        </div>
      </div>

      {stage ? <div className="font-mono text-xs text-sand">{stage}…</div> : null}
      {impact ? (
        <div className="rounded-lg border border-sand/30 bg-sand/10 p-4 text-sm text-sand">{impact}</div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <PlanCard title="Current" plan={current} />
        <PlanCard title="Recommended" plan={recommended} accent />
      </div>

      {result && current && recommended ? (
        <section className="rounded-lg border border-line bg-ink-900/80 p-4 shadow-panel">
          <SectionKicker>Expected impact</SectionKicker>
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
            <Impact label="SLA compliance" from={formatPct(current.metrics.sla_compliance_pct)} to={formatPct(recommended.metrics.sla_compliance_pct)} />
            <Impact label="Projected late orders" from={String(current.metrics.projected_late_orders)} to={String(recommended.metrics.projected_late_orders)} />
            <Impact label="Labor movement" from="—" to={`${recommended.metrics.movement_count} workers reassigned`} />
            <Impact
              label="Estimated cost impact"
              from={formatUsd(current.metrics.overtime_cost)}
              to={formatUsd(recommended.metrics.overtime_cost)}
            />
            <Impact label="Decision confidence" from="—" to={result.status === "optimal" ? "High" : "Medium"} />
          </div>
          <div className="mt-4 font-mono text-[11px] text-mist">
            Solver {result.solver} · {result.status} · objective {result.objective_score} · {result.solve_ms} ms
          </div>
        </section>
      ) : (
        <div className="rounded-lg border border-line bg-ink-900 p-6 text-sm text-mist">
          Trigger the afternoon volume spike, then generate a decision. The optimizer — not an LLM — produces the plan.
        </div>
      )}

      {shownExplanation ? (
        <section className="rounded-lg border border-line bg-ink-900/80 p-4 shadow-panel">
          <SectionKicker>AI decision explanation</SectionKicker>
          <p className="mt-3 max-w-4xl text-sm leading-6 text-zinc-200">{shownExplanation.narrative}</p>
          <div className="mt-2 text-[11px] uppercase tracking-[0.16em] text-mist">Source · {shownExplanation.source}</div>
          <button type="button" className="mt-4 text-sm text-sand" onClick={() => setAuditOpen((value) => !value)}>
            {auditOpen ? "Hide" : "Why did the system decide this?"}
          </button>
          {auditOpen ? (
            <div className="mt-4 grid gap-4 text-[13px] md:grid-cols-2">
              <Audit title="Input conditions" items={asLines(shownExplanation.audit.input_conditions)} />
              <Audit title="Important constraints" items={shownExplanation.audit.important_constraints} />
              <Audit title="Optimization objective" items={asLines(shownExplanation.audit.optimization_objective)} />
              <Audit
                title="Alternative considerations"
                items={shownExplanation.audit.alternative_considerations.map((item) => `${item.name}: ${item.reason}`)}
              />
              <Audit title="Final tradeoffs" items={asLines(shownExplanation.audit.final_tradeoffs)} />
            </div>
          ) : null}
        </section>
      ) : null}

      {result ? (
        <section className="rounded-lg border border-line bg-ink-900/80 p-4">
          <SectionKicker>Worker moves</SectionKicker>
          <table className="mt-3 w-full text-left text-[13px]">
            <thead className="text-[11px] uppercase tracking-[0.14em] text-mist">
              <tr>
                <th className="py-2">Worker</th>
                <th>From</th>
                <th>To</th>
              </tr>
            </thead>
            <tbody>
              {result.plan.assignments
                .filter((item) => item.moved)
                .map((item) => (
                  <tr key={item.worker_id} className="border-t border-line">
                    <td className="py-2">{item.worker_name}</td>
                    <td>{item.from_zone_id ? zoneCode(item.from_zone_id) : "—"}</td>
                    <td>{zoneCode(item.to_zone_id)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </section>
      ) : null}
    </div>
  );
}

function PlanCard({ title, plan, accent = false }: { title: string; plan?: AssignmentPlan; accent?: boolean }) {
  return (
    <article className={`rounded-lg border p-4 shadow-panel ${accent ? "border-sand/40 bg-sand/5" : "border-line bg-ink-900/80"}`}>
      <div className="text-[11px] uppercase tracking-[0.2em] text-mist">{title}</div>
      {plan ? (
        <>
          <ul className="mt-4 space-y-2 font-mono text-sm">
            {plan.zone_staffing.map((item) => (
              <li key={item.zone_id} className="flex justify-between">
                <span>Zone {zoneCode(item.zone_id)}</span>
                <span>{item.workers} workers</span>
              </li>
            ))}
          </ul>
          <div className="mt-4 text-sm text-mist">
            Projected late orders: <span className="font-mono text-zinc-100">{plan.metrics.projected_late_orders}</span>
          </div>
        </>
      ) : (
        <p className="mt-4 text-sm text-mist">No plan yet.</p>
      )}
    </article>
  );
}

function Impact({ label, from, to }: { label: string; from: string; to: string }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-[0.16em] text-mist">{label}</div>
      <div className="mt-1 font-mono text-sm text-zinc-100">
        {from} <span className="text-mist">→</span> {to}
      </div>
    </div>
  );
}

function Audit({ title, items }: { title: string; items: string[] }) {
  return (
    <div>
      <div className="text-[11px] uppercase tracking-[0.16em] text-mist">{title}</div>
      <ul className="mt-2 space-y-1 text-zinc-300">
        {items.map((item) => (
          <li key={item}>— {item}</li>
        ))}
      </ul>
    </div>
  );
}

function asLines(value: Record<string, unknown>): string[] {
  return Object.entries(value).map(([key, item]) => `${key}: ${typeof item === "object" ? JSON.stringify(item) : String(item)}`);
}
