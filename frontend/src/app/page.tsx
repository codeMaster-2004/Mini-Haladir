"use client";

import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { DisruptionBanner } from "@/components/dashboard/disruption-banner";
import { HealthCards, SectionKicker } from "@/components/dashboard/health-cards";
import { OperationalGraph } from "@/components/dashboard/operational-graph";
import { api } from "@/lib/api";
import { zoneCode } from "@/lib/utils";

export default function DashboardPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["state"], queryFn: api.state });

  if (isLoading) return <Empty>Loading operational state…</Empty>;
  if (error || !data) return <Empty>Cannot reach the Mini Haladir API. Start the backend on port 8000.</Empty>;

  const staffing = data.current_plan.zone_staffing.map((item) => ({
    zone: zoneCode(item.zone_id),
    workers: item.workers,
    late: item.projected_late,
  }));

  return (
    <div className="space-y-5">
      <div>
        <div className="text-[11px] uppercase tracking-[0.22em] text-sand">Operations</div>
        <h1 className="mt-1 text-2xl text-zinc-50">What should we do now?</h1>
      </div>
      <DisruptionBanner state={data} />
      <HealthCards state={data} />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.4fr_0.8fr]">
        <div className="rounded-lg border border-line bg-ink-900/80 p-4 shadow-panel">
          <SectionKicker>What is at risk</SectionKicker>
          <div className="mt-1 text-sm text-zinc-200">
            {data.health.projected_late_orders} projected late orders · SLA {data.health.sla_compliance_pct.toFixed(1)}%
          </div>
          <div className="mt-4 h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={staffing}>
                <CartesianGrid stroke="#232a36" vertical={false} />
                <XAxis dataKey="zone" stroke="#9aa3b2" fontSize={12} />
                <YAxis stroke="#9aa3b2" fontSize={12} />
                <Tooltip
                  contentStyle={{ background: "#12151c", border: "1px solid #232a36", fontSize: 12 }}
                />
                <Bar dataKey="workers" fill="#d7a13b" radius={3} />
                <Bar dataKey="late" fill="#e85d4c" radius={3} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <DoNow state={data} />
      </div>
      <OperationalGraph state={data} />
    </div>
  );
}

function DoNow({ state }: { state: import("@/lib/types").CanonicalState }) {
  const rec = state.recommended;
  return (
    <div className="rounded-lg border border-line bg-ink-900/80 p-4 shadow-panel">
      <SectionKicker>What should we do</SectionKicker>
      {rec ? (
        <div className="mt-3 space-y-2 text-sm text-zinc-200">
          <p>
            Reassign {rec.plan.metrics.movement_count} workers. Late orders {rec.current_plan.metrics.projected_late_orders} →{" "}
            {rec.plan.metrics.projected_late_orders}.
          </p>
          <a href="/decision-center" className="inline-block text-sand">
            Open Decision Center →
          </a>
        </div>
      ) : state.disruptions.length ? (
        <p className="mt-3 text-sm text-mist">
          Disruption is active. Generate a new plan to produce a constrained recommendation — the LLM will only explain
          it.
        </p>
      ) : (
        <p className="mt-3 text-sm text-mist">No action required. Run the afternoon volume spike when you are ready.</p>
      )}
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <div className="rounded-lg border border-line bg-ink-900 p-8 text-sm text-mist">{children}</div>;
}
