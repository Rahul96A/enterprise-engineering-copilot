"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status";

export default function WorkflowsPage() {
  const qc = useQueryClient();
  const defs = useQuery({ queryKey: ["wfs"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/workflows") });
  const inst = useQuery({ queryKey: ["wfi"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/workflows/instances") });
  const approvals = useQuery({ queryKey: ["appr"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/approvals") });
  const start = useMutation({
    mutationFn: () =>
      api("/api/v1/workflows/instances", {
        method: "POST",
        body: JSON.stringify({ workflow_slug: "engineering-lifecycle", title: "New lifecycle instance" }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["wfi"] }),
  });
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Workflows</h1>
        <button onClick={() => start.mutate()} className="rounded bg-amber-600 px-3 py-1.5 text-sm">
          Start lifecycle
        </button>
      </div>
      {(defs.data || []).map((w) => (
        <section key={String(w.id)} className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="font-semibold">{String(w.name)}</h2>
          <p className="text-sm text-slate-400">{String(w.description)}</p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            {((w.states as { id: string; label: string }[]) || []).map((s) => (
              <span key={s.id} className="rounded border border-ink-600 px-2 py-1">
                {s.label}
              </span>
            ))}
          </div>
        </section>
      ))}
      <section>
        <h2 className="mb-2 text-sm font-semibold">Instances</h2>
        <ul className="space-y-2 text-sm">
          {(inst.data || []).map((i) => (
            <li key={String(i.id)} className="flex items-center justify-between rounded border border-ink-600 bg-ink-800 px-3 py-2">
              <span>{String(i.title)}</span>
              <StatusBadge value={String(i.current_state)} />
            </li>
          ))}
        </ul>
      </section>
      <section>
        <h2 className="mb-2 text-sm font-semibold">Pending approvals</h2>
        <ul className="space-y-2 text-sm">
          {(approvals.data || []).map((a) => (
            <li key={String(a.id)} className="rounded border border-ink-600 bg-ink-800 p-3">
              <div className="font-mono text-amber-300">{String(a.action)}</div>
              <div className="text-xs text-slate-500">{String(a.resource_type)}</div>
              <div className="mt-2 flex gap-2">
                <button
                  className="rounded bg-emerald-700 px-2 py-1 text-xs"
                  onClick={async () => {
                    await api(`/api/v1/approvals/${a.id}/decide`, { method: "POST", body: JSON.stringify({ decision: "approved" }) });
                    qc.invalidateQueries();
                  }}
                >
                  Approve
                </button>
                <button
                  className="rounded bg-rose-800 px-2 py-1 text-xs"
                  onClick={async () => {
                    await api(`/api/v1/approvals/${a.id}/decide`, { method: "POST", body: JSON.stringify({ decision: "rejected" }) });
                    qc.invalidateQueries();
                  }}
                >
                  Reject
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
