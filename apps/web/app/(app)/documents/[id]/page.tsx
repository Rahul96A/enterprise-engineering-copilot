"use client";

import { useQuery } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status";
import { useMemo, useState } from "react";

type Detail = {
  document: { title: string; filename: string; status: string; classification?: string };
  revisions: { id: string; revision_code: string; version_number: number; status: string; summary?: string; checksum_sha256: string }[];
  pages: { page_number: number; text: string }[];
  chunks: { id: string; index: number; page?: number; section?: string; text: string }[];
  related_entities: { type: string; code: string; name: string }[];
  current_revision?: { revision_code: string; summary?: string };
};

export default function DocumentViewerPage() {
  const { id } = useParams<{ id: string }>();
  const sp = useSearchParams();
  const highlight = sp.get("chunk");
  const q = useQuery({ queryKey: ["document", id], queryFn: () => api<Detail>(`/api/v1/documents/${id}`) });
  const [page, setPage] = useState(1);
  const [qtext, setQtext] = useState("");
  const pages = q.data?.pages || [];
  const current = pages.find((p) => p.page_number === page) || pages[0];
  const marked = useMemo(() => {
    if (!current) return "";
    let t = current.text;
    if (qtext) {
      const re = new RegExp(qtext.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "ig");
      t = t.replace(re, (m) => `⟦${m}⟧`);
    }
    return t;
  }, [current, qtext]);

  if (!q.data) return <div className="text-slate-400">Loading document…</div>;
  const d = q.data;
  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
      <div>
        <h1 className="text-xl font-semibold">{d.document.title}</h1>
        <div className="mt-1 flex gap-2 text-xs text-slate-400">
          <StatusBadge value={d.document.status} />
          <span>{d.document.classification}</span>
          <span>rev {d.current_revision?.revision_code}</span>
        </div>
        <div className="mt-3 flex items-center gap-2">
          <button className="rounded border border-ink-600 px-2 py-1 text-xs" onClick={() => setPage(Math.max(1, page - 1))}>
            Prev
          </button>
          <span className="text-xs text-slate-400">
            Page {page} / {pages.length || 1}
          </span>
          <button className="rounded border border-ink-600 px-2 py-1 text-xs" onClick={() => setPage(Math.min(pages.length || 1, page + 1))}>
            Next
          </button>
          <input
            placeholder="Find in page"
            className="ml-auto rounded border border-ink-600 bg-ink-800 px-2 py-1 text-xs"
            value={qtext}
            onChange={(e) => setQtext(e.target.value)}
          />
          <a className="text-xs text-amber-400" href={`/api/v1/documents/${id}/download`}>
            Download
          </a>
        </div>
        <pre className="mt-3 max-h-[70vh] overflow-auto whitespace-pre-wrap rounded border border-ink-600 bg-ink-800 p-4 text-sm leading-relaxed">
          {marked.replace(/⟦/g, "").replace(/⟧/g, "")}
        </pre>
        {highlight && (
          <div className="mt-2 text-xs text-teal-300">Citation chunk {highlight} — matching current revision only.</div>
        )}
      </div>
      <aside className="space-y-4">
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Revision history</h2>
          <ul className="mt-2 space-y-2 text-sm">
            {d.revisions.map((r) => (
              <li key={r.id} className="border-b border-ink-600 pb-2">
                <div className="flex justify-between">
                  <span className="font-mono">Rev {r.revision_code}</span>
                  <StatusBadge value={r.status} />
                </div>
                <div className="text-[11px] text-slate-500">v{r.version_number} · {r.checksum_sha256.slice(0, 12)}</div>
                <div className="text-xs text-slate-400">{r.summary}</div>
              </li>
            ))}
          </ul>
        </section>
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">AI summary</h2>
          <p className="mt-2 text-sm text-slate-300">{d.current_revision?.summary || "No summary yet."}</p>
        </section>
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Related entities</h2>
          <ul className="mt-2 space-y-1 text-sm">
            {d.related_entities.map((e, i) => (
              <li key={i}>
                <span className="text-[11px] uppercase text-slate-500">{e.type}</span>{" "}
                <span className="font-mono text-teal-300">{e.code}</span> {e.name}
              </li>
            ))}
          </ul>
        </section>
      </aside>
    </div>
  );
}
