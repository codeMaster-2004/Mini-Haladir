"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { SectionKicker } from "@/components/dashboard/health-cards";
import { formatPct } from "@/lib/utils";

export default function FeedbackPage() {
  const queryClient = useQueryClient();
  const { data } = useQuery({ queryKey: ["feedback"], queryFn: api.feedback });
  const accept = useMutation({
    mutationFn: api.acceptRule,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["feedback"] }),
  });
  const reject = useMutation({
    mutationFn: api.rejectRule,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["feedback"] }),
  });

  const stats = data?.stats ?? {};

  return (
    <div className="space-y-5">
      <div>
        <div className="text-[11px] uppercase tracking-[0.22em] text-sand">Feedback Loop</div>
        <h1 className="mt-1 text-2xl text-zinc-50">Decision intelligence from operator behavior</h1>
        <p className="mt-2 max-w-3xl text-sm text-mist">
          Heuristic learner <span className="text-zinc-200">{data?.learner ?? "heuristic_v1"}</span> — not a trained
          model. The interface is stable so a real learning system can replace it later.
        </p>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Accepted" value={stats.accepted ?? 0} />
        <Stat label="Overridden" value={stats.overridden ?? 0} />
        <Stat label="Better than expected" value={stats.better_than_expected ?? 0} />
        <Stat label="Worse than expected" value={stats.worse_than_expected ?? 0} />
      </div>
      {(data?.rules ?? []).map((rule) => (
        <article key={rule.id} className="rounded-lg border border-line bg-ink-900/80 p-5 shadow-panel">
          <SectionKicker>Proposed learned constraint</SectionKicker>
          <h2 className="mt-2 text-lg text-zinc-100">{rule.title}</h2>
          <p className="mt-2 text-sm text-mist">{rule.description}</p>
          <blockquote className="mt-4 border-l-2 border-sand pl-4 text-sm text-zinc-200">{rule.proposed_constraint}</blockquote>
          <div className="mt-3 font-mono text-sm text-sand">Confidence {formatPct(rule.confidence * 100, 0)}</div>
          <ul className="mt-3 space-y-1 text-[13px] text-mist">
            {rule.evidence.map((item) => (
              <li key={item}>— {item}</li>
            ))}
          </ul>
          <div className="mt-4 flex items-center gap-2">
            <button
              type="button"
              onClick={() => accept.mutate(rule.id)}
              className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-1.5 text-sm text-emerald-300"
            >
              Accept rule
            </button>
            <button
              type="button"
              onClick={() => reject.mutate(rule.id)}
              className="rounded-md border border-line px-3 py-1.5 text-sm"
            >
              Reject rule
            </button>
            <span className="text-[11px] uppercase tracking-[0.16em] text-mist">{rule.status}</span>
          </div>
        </article>
      ))}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-line bg-ink-900 p-4">
      <div className="text-[10px] uppercase tracking-[0.16em] text-mist">{label}</div>
      <div className="mt-2 font-mono text-2xl">{value}</div>
    </div>
  );
}
