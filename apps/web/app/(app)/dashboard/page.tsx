"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import Link from "next/link";

type Dash = {
  documents_processed: number;
  processing_failures: number;
  active_workflows: number;
  open_reviews: number;
  agent_activity: number;
  open_ncrs: number;
  open_tickets: number;
  products: number;
  requirements: number;
  knowledge_coverage: Record<string, number>;
  recent_activity: { id: string; action: string; resource_type: string; result: string; at: string }[];
  recent_agent_runs: { id: string; status: string; input: string; citation_coverage: number | null; at: string }[];
};

function Card({ label, value, hint }: { label: string; value: number | string; hint?: string }) {
  return (
    <div className="rounded border border-ink-600 bg-ink-800 p-4">
      <div className="text-[11px] uppercase tracking-wide text-slate-400">{label}</div>
      <div className="mt-1 text-2xl font-semibold">{value}</div>
      {hint && <div className="mt-1 text-xs text-slate-500">{hint}</div>}
    </div>
  );
}

export default function DashboardPage() {
  const { data, error } = useQuery({ queryKey: ["dashboard"], queryFn: () => api<Dash>("/api/v1/dashboard") });
  if (error) return <div className="text-rose-400">{(error as Error).message}</div>;
  if (!data) return <div className="text-slate-400">Loading dashboard…</div>;
  return (
    <div>
      <h1 className="text-xl font-semibold">Engineering operations</h1>
      <p className="mt-1 text-sm text-slate-400">Live counts from this tenant. Nothing here is decorative.</p>
      <div className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Card label="Documents processed" value={data.documents_processed} />
        <Card label="Processing failures" value={data.processing_failures} />
        <Card label="Active workflows" value={data.active_workflows} />
        <Card label="Open reviews / tasks" value={data.open_reviews} />
        <Card label="Agent runs" value={data.agent_activity} />
        <Card label="Open NCRs" value={data.open_ncrs} />
        <Card label="Support tickets" value={data.open_tickets} />
        <Card label="Requirements" value={data.requirements} />
      </div>
      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Knowledge coverage</h2>
          <ul className="mt-3 space-y-1 text-sm text-slate-300">
            {Object.entries(data.knowledge_coverage).map(([k, v]) => (
              <li key={k} className="flex justify-between">
                <span className="capitalize">{k.replace("_", " ")}</span>
                <span className="font-mono">{v}</span>
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Recent agent activity</h2>
          <ul className="mt-3 space-y-2 text-sm">
            {data.recent_agent_runs.map((r) => (
              <li key={r.id} className="border-b border-ink-600 pb-2 last:border-0">
                <div className="text-slate-200">{r.input}</div>
                <div className="text-[11px] text-slate-500">
                  {r.status} · citation coverage {r.citation_coverage ?? "n/a"}
                </div>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section className="mt-4 rounded border border-amber-500/30 bg-amber-500/5 p-4 text-sm">
        <div className="font-semibold text-amber-200">Demo scenario</div>
        <p className="mt-1 text-slate-300">
          Northstar Energy ticket <span className="font-mono">TKT-8841</span> reports premature HV-900 valve failure.
          Open Copilot with the Customer Support or Change Impact agent and ask: what changed, has this failed before,
          which requirements are affected, what action is recommended.
        </p>
        <Link href="/copilot" className="mt-2 inline-block text-amber-400 hover:underline">
          Open Copilot →
        </Link>
      </section>
    </div>
  );
}
