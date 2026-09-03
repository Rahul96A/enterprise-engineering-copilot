"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status";

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const q = useQuery({
    queryKey: ["product", id],
    queryFn: () =>
      api<{
        code: string;
        name: string;
        status: string;
        description?: string;
        graph: { nodes: { entity_type: string; code: string; name: string; status: string }[]; edges: unknown[] };
        timeline: { entity_type: string; code: string; name: string; date?: string; summary?: string }[];
      }>(`/api/v1/products/${id}`),
  });
  if (!q.data) return <div className="text-slate-400">Loading…</div>;
  const p = q.data;
  const grouped: Record<string, typeof p.graph.nodes> = {};
  for (const n of p.graph?.nodes || []) {
    grouped[n.entity_type] = grouped[n.entity_type] || [];
    grouped[n.entity_type].push(n);
  }
  return (
    <div>
      <div className="text-[11px] uppercase text-slate-500">Product</div>
      <h1 className="text-xl font-semibold">
        {p.code} · {p.name}
      </h1>
      <div className="mt-2">
        <StatusBadge value={p.status} />
      </div>
      <p className="mt-3 max-w-3xl text-sm text-slate-300">{p.description}</p>
      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Related engineering objects</h2>
          {Object.entries(grouped).map(([type, nodes]) => (
            <div key={type} className="mt-3">
              <div className="text-[11px] uppercase text-slate-500">{type}</div>
              <ul className="mt-1 space-y-1 text-sm">
                {nodes.map((n) => (
                  <li key={n.code} className="flex justify-between gap-2">
                    <span>
                      <span className="font-mono text-amber-300">{n.code}</span> {n.name}
                    </span>
                    <StatusBadge value={n.status} />
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Lifecycle timeline</h2>
          <ol className="mt-3 space-y-3 border-l border-ink-600 pl-4">
            {(p.timeline || []).map((e, i) => (
              <li key={i} className="text-sm">
                <div className="text-[11px] text-slate-500">{e.date || "undated"} · {e.entity_type}</div>
                <div>
                  <span className="font-mono text-teal-300">{e.code}</span> {e.name}
                </div>
                {e.summary && <div className="text-slate-400">{e.summary}</div>}
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}
