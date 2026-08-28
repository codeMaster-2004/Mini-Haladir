"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, GitBranch, History, Layers3, Scale } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { href: "/", label: "Operations", icon: Activity },
  { href: "/decision-center", label: "Decision Center", icon: Scale },
  { href: "/decisions", label: "Decision History", icon: History },
  { href: "/feedback", label: "Feedback Loop", icon: GitBranch },
  { href: "/integrations", label: "Integration Layer", icon: Layers3 },
];

export function Sidebar() {
  const pathname = usePathname();
  const { data } = useQuery({ queryKey: ["state"], queryFn: api.state });
  const late = data?.health.projected_late_orders ?? 0;

  return (
    <aside className="flex w-[232px] shrink-0 flex-col border-r border-line bg-ink-900">
      <div className="flex items-center gap-3 border-b border-line px-4 py-4">
        <LogoMark />
        <div>
          <div className="text-[13px] font-semibold tracking-[0.18em] text-zinc-100">MINI HALADIR</div>
          <div className="text-[10px] uppercase tracking-[0.22em] text-mist">Decision intelligence</div>
        </div>
      </div>
      <nav className="flex flex-1 flex-col gap-0.5 p-3">
        {NAV.map((item) => {
          const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] transition",
                active ? "bg-ink-700 text-zinc-100" : "text-mist hover:bg-ink-800 hover:text-zinc-200",
              )}
            >
              <Icon size={15} strokeWidth={1.6} />
              {item.label}
            </Link>
          );
        })}
      </nav>
      <div className="border-t border-line p-4 text-[11px] text-mist">
        <div className="uppercase tracking-[0.16em]">Site</div>
        <div className="mt-1 text-zinc-200">Chicago Fulfillment Center</div>
        <div className="mt-3 uppercase tracking-[0.16em]">Projected late</div>
        <div className={cn("mt-1 font-mono text-sm", late > 40 ? "text-rose-400" : "text-emerald-400")}>{late}</div>
      </div>
    </aside>
  );
}

export function LogoMark() {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" aria-hidden>
      <rect x="1" y="1" width="26" height="26" rx="4" fill="#12151c" stroke="#d7a13b" strokeWidth="1.2" />
      <path d="M7 19.5 L14 8.5 L21 19.5" fill="none" stroke="#d7a13b" strokeWidth="1.6" />
      <path d="M10 19.5 L14 13.2 L18 19.5" fill="none" stroke="#e7ebf2" strokeWidth="1.2" />
    </svg>
  );
}
