"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pause, Play, RotateCcw, SkipForward, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { cn, formatClock, statusLabel } from "@/lib/utils";

export function Header() {
  const queryClient = useQueryClient();
  const { data } = useQuery({ queryKey: ["state"], queryFn: api.state, refetchInterval: 4000 });
  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["state"] });

  const start = useMutation({ mutationFn: api.start, onSuccess: invalidate });
  const pause = useMutation({ mutationFn: api.pause, onSuccess: invalidate });
  const advance = useMutation({ mutationFn: () => api.advance(5), onSuccess: invalidate });
  const reset = useMutation({ mutationFn: api.reset, onSuccess: invalidate });
  const disrupt = useMutation({
    mutationFn: (kind: string) => api.disrupt(kind),
    onSuccess: invalidate,
  });

  const status = data?.status ?? "normal";

  return (
    <header className="flex h-14 items-center justify-between border-b border-line bg-ink-900/90 px-5 backdrop-blur">
      <div className="flex items-center gap-6">
        <div>
          <div className="text-[10px] uppercase tracking-[0.2em] text-mist">Warehouse</div>
          <div className="text-sm text-zinc-100">{data?.warehouse.name ?? "Chicago Fulfillment Center"}</div>
        </div>
        <div className="h-8 w-px bg-line" />
        <div>
          <div className="text-[10px] uppercase tracking-[0.2em] text-mist">Simulation clock</div>
          <div className="font-mono text-sm text-zinc-100">{formatClock(data?.now_minute ?? 14 * 60)}</div>
        </div>
        <StatusPill status={status} />
      </div>
      <div className="flex items-center gap-2">
        <HeaderButton onClick={() => (data?.simulation_running ? pause.mutate() : start.mutate())}>
          {data?.simulation_running ? <Pause size={13} /> : <Play size={13} />}
          {data?.simulation_running ? "Pause" : "Run simulation"}
        </HeaderButton>
        <HeaderButton onClick={() => advance.mutate()}>
          <SkipForward size={13} /> Advance +5m
        </HeaderButton>
        <HeaderButton onClick={() => disrupt.mutate("afternoon_volume_spike")} emphasis>
          <Zap size={13} /> Afternoon volume spike
        </HeaderButton>
        <select
          className="rounded-md border border-line bg-ink-800 px-2 py-1.5 text-[12px] text-zinc-200"
          defaultValue=""
          onChange={(event) => {
            if (event.target.value) disrupt.mutate(event.target.value);
            event.target.value = "";
          }}
        >
          <option value="" disabled>
            More disruptions
          </option>
          <option value="zone_closure">Zone A closure</option>
          <option value="priority_change">Premium SLA tightening</option>
        </select>
        <HeaderButton onClick={() => reset.mutate()}>
          <RotateCcw size={13} /> Reset
        </HeaderButton>
      </div>
    </header>
  );
}

function StatusPill({ status }: { status: string }) {
  const tone =
    status === "disruption_detected" || status === "reoptimizing"
      ? "border-rose-500/40 bg-rose-500/10 text-rose-300"
      : status === "monitoring"
        ? "border-sand/40 bg-sand/10 text-sand"
        : "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  return (
    <div className={cn("rounded-full border px-2.5 py-1 text-[11px] uppercase tracking-[0.16em]", tone)}>
      {statusLabel(status)}
    </div>
  );
}

function HeaderButton({
  children,
  onClick,
  emphasis = false,
}: {
  children: React.ReactNode;
  onClick: () => void;
  emphasis?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[12px] transition",
        emphasis
          ? "border-sand/40 bg-sand/10 text-sand hover:bg-sand/20"
          : "border-line bg-ink-800 text-zinc-200 hover:border-zinc-500 hover:bg-ink-700",
      )}
    >
      {children}
    </button>
  );
}
