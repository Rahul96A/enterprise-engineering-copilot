"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";

export default function EntityPage() {
  const { id } = useParams<{ id: string }>();
  const q = useQuery({
    queryKey: ["entity", id],
    queryFn: () =>
      api<{
        entity: { code: string; name: string; entity_type: string; summary?: string };
        related: { code: string; name: string; entity_type: string }[];
        relationships: { type: string; from: string; to: string }[];
        timeline: { date?: string; code: string; name: string; entity_type: string }[];
      }>(`/api/v1/entities/${id}`),
  });
  if (!q.data) return <div className="text-slate-400">Loading…</div>;
  const e = q.data.entity;
  return (
    <div>
      <div className="text-[11px] uppercase text-slate-500">{e.entity_type}</div>
      <h1 className="text-xl font-semibold">
        {e.code} · {e.name}
      </h1>
      <p className="mt-2 max-w-3xl text-sm text-slate-300">{e.summary}</p>
      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Relationships</h2>
          <ul className="mt-2 space-y-1 text-sm">
            {q.data.related.map((n, i) => (
              <li key={i}>
                <span className="text-[11px] uppercase text-slate-500">{n.entity_type}</span>{" "}
                <span className="font-mono text-teal-300">{n.code}</span> {n.name}
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Timeline</h2>
          <ol className="mt-2 space-y-2 text-sm">
            {q.data.timeline.map((t, i) => (
              <li key={i}>
                <span className="text-slate-500">{t.date || "—"}</span> {t.code} {t.name}
              </li>
            ))}
          </ol>
        </section>
      </div>
    </div>
  );
}
