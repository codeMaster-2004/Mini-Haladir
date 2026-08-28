"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api } from "@/lib/api";
import type { CanonicalState } from "@/lib/types";

const STAGES = [
  "Analyzing operational graph",
  "Evaluating constraints",
  "Generating feasible plans",
  "Optimizing objective",
  "Decision ready",
];

export function DisruptionBanner({ state }: { state: CanonicalState }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [stage, setStage] = useState<string | null>(null);

  const optimize = useMutation({
    mutationFn: async () => {
      for (const item of STAGES.slice(0, 4)) {
        setStage(item);
        await new Promise((resolve) => setTimeout(resolve, 280));
      }
      setStage(STAGES[4]);
      return api.optimize();
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["state"] });
      router.push("/decision-center");
      setStage(null);
    },
    onError: () => setStage(null),
  });

  if (!state.disruptions.length) {
    return (
      <div className="rounded-lg border border-line bg-ink-900/80 p-4">
        <div className="text-[11px] uppercase tracking-[0.2em] text-emerald-400">System healthy</div>
        <p className="mt-2 max-w-3xl text-sm text-mist">
          Forecast and actual volume are aligned. Labor is covering the current wave schedule. Trigger the afternoon
          volume spike to see the decision loop.
        </p>
      </div>
    );
  }

  const late = state.health.projected_late_orders;
  return (
    <section className="rounded-lg border border-rose-500/30 bg-rose-950/20 p-4 shadow-panel">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="text-[11px] uppercase tracking-[0.22em] text-rose-300">Operational exception</div>
          <h2 className="mt-2 text-xl text-zinc-100">Inbound volume is {state.volume_vs_forecast_pct.toFixed(0)}% above forecast.</h2>
          <p className="mt-2 max-w-2xl text-sm text-zinc-300">
            {state.disruptions.map((item) => item.title).join(" · ")}. Current labor plan is projected to miss{" "}
            <span className="font-mono text-rose-300">{late}</span> SLA deadlines.
          </p>
          <ul className="mt-3 space-y-1 text-sm text-mist">
            {state.disruptions.map((item) => (
              <li key={item.id}>— {item.description}</li>
            ))}
          </ul>
        </div>
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={() => document.getElementById("operational-graph")?.scrollIntoView({ behavior: "smooth" })}
            className="rounded-md border border-line bg-ink-800 px-3 py-2 text-sm text-zinc-200"
          >
            Analyze impact
          </button>
          <button
            type="button"
            onClick={() => optimize.mutate()}
            disabled={optimize.isPending}
            className="rounded-md border border-sand/50 bg-sand/15 px-3 py-2 text-sm text-sand"
          >
            {optimize.isPending ? stage ?? "Generating decision…" : "Generate new plan"}
          </button>
        </div>
      </div>
      {stage ? (
        <div className="mt-4 font-mono text-[12px] text-sand">
          {STAGES.map((item) => (
            <span key={item} className={item === stage ? "text-sand" : "text-zinc-600"}>
              {item === stage ? `▸ ${item}` : `  ${item}`}
              {"  "}
            </span>
          ))}
        </div>
      ) : null}
    </section>
  );
}
