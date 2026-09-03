"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import Link from "next/link";

export default function AgentsPage() {
  const q = useQuery({ queryKey: ["agents"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/agents") });
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Agents</h1>
      <div className="grid gap-3 md:grid-cols-2">
        {(q.data || []).map((a) => (
          <div key={String(a.slug)} className="rounded border border-ink-600 bg-ink-800 p-4">
            <div className="text-sm font-semibold">{String(a.name)}</div>
            <div className="text-[11px] text-slate-500">
              {String(a.slug)} · v{String(a.version)}
            </div>
            <p className="mt-2 text-sm text-slate-300">{String(a.description)}</p>
            <div className="mt-2 flex flex-wrap gap-1">
              {((a.tools as string[]) || []).map((t) => (
                <span key={t} className="rounded bg-white/5 px-1.5 py-0.5 font-mono text-[10px] text-slate-400">
                  {t}
                </span>
              ))}
            </div>
            <Link href="/copilot" className="mt-3 inline-block text-xs text-amber-400">
              Run in Copilot →
            </Link>
          </div>
        ))}
      </div>
    </div>
  );
}
