"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import Link from "next/link";

export default function SearchPage() {
  const [q, setQ] = useState("ECO-492");
  const [res, setRes] = useState<{ documents: Record<string, unknown>[]; entities: Record<string, unknown>[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  async function run() {
    setErr(null);
    try {
      setRes(await api("/api/v1/search", { method: "POST", body: JSON.stringify({ query: q }) }));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Search failed");
    }
  }
  return (
    <div>
      <h1 className="text-xl font-semibold">Engineering search</h1>
      <div className="mt-4 flex gap-2">
        <input className="flex-1 rounded border border-ink-600 bg-ink-800 px-3 py-2 text-sm" value={q} onChange={(e) => setQ(e.target.value)} />
        <button onClick={run} className="rounded bg-amber-600 px-4 py-2 text-sm">
          Search
        </button>
      </div>
      {err && <div className="mt-2 text-sm text-rose-400">{err}</div>}
      {res && (
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          <section>
            <h2 className="text-sm font-semibold">Documents</h2>
            <ul className="mt-2 space-y-3">
              {res.documents.map((d, i) => (
                <li key={i} className="rounded border border-ink-600 bg-ink-800 p-3 text-sm">
                  <Link className="text-amber-300" href={`/documents/${d.document_id}`}>
                    {String(d.title)} rev {String(d.revision)}
                  </Link>
                  <div className="text-[11px] text-slate-500">
                    {String(d.retrieval_method)} · score {String(d.score)}
                  </div>
                  <p className="mt-1 text-slate-300">{String(d.text).slice(0, 280)}</p>
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2 className="text-sm font-semibold">Entities</h2>
            <ul className="mt-2 space-y-2 text-sm">
              {res.entities.map((e, i) => (
                <li key={i}>
                  <span className="text-[11px] uppercase text-slate-500">{String(e.type)}</span>{" "}
                  <Link className="font-mono text-teal-300" href={`/knowledge/${e.id}`}>
                    {String(e.code)}
                  </Link>{" "}
                  {String(e.name)}
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  );
}
