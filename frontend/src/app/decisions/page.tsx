"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { api } from "@/lib/api";
import { SectionKicker } from "@/components/dashboard/health-cards";

export default function DecisionsPage() {
  const { data, isLoading } = useQuery({ queryKey: ["decisions"], queryFn: api.decisions });
  const items = data?.items ?? [];

  return (
    <div className="space-y-5">
      <div>
        <div className="text-[11px] uppercase tracking-[0.22em] text-sand">Decision History</div>
        <h1 className="mt-1 text-2xl text-zinc-50">Recorded operational decisions</h1>
      </div>
      {isLoading ? <p className="text-sm text-mist">Loading…</p> : null}
      {!isLoading && items.length === 0 ? (
        <div className="rounded-lg border border-line bg-ink-900 p-6 text-sm text-mist">
          No decisions yet. Accept or override a plan in the Decision Center.
        </div>
      ) : (
        <div className="overflow-hidden rounded-lg border border-line bg-ink-900/80">
          <table className="w-full text-left text-[13px]">
            <thead className="bg-ink-800 text-[11px] uppercase tracking-[0.14em] text-mist">
              <tr>
                <th className="px-4 py-3">When</th>
                <th>Action</th>
                <th>Disruption</th>
                <th>Expected late</th>
                <th>Actual late</th>
                <th>Outcome</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id} className="border-t border-line hover:bg-ink-800/60">
                  <td className="px-4 py-3 font-mono text-[12px]">
                    <Link href={`/decisions/${item.id}`} className="text-sand">
                      {new Date(item.created_at).toLocaleString()}
                    </Link>
                  </td>
                  <td className="capitalize">{item.action}</td>
                  <td className="max-w-[280px] truncate text-mist">{item.disruption_summary}</td>
                  <td className="font-mono">{item.expected_late}</td>
                  <td className="font-mono">{item.actual_late}</td>
                  <td className={item.better_than_expected ? "text-emerald-400" : "text-rose-400"}>
                    {item.better_than_expected ? "Better than expected" : "Worse than expected"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <SectionKicker>Accept a plan to generate a simulated actual outcome for the feedback loop</SectionKicker>
    </div>
  );
}
