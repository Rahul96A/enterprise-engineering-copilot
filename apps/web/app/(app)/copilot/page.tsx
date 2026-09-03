"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/status";
import Link from "next/link";

type Agent = { slug: string; name: string; description: string; version: string; tools: string[] };
type Run = {
  id: string;
  status: string;
  output_text: string;
  output: {
    summary?: string;
    claims?: { claim: string; confidence: number; insufficient_evidence?: boolean; evidence?: Record<string, unknown>[] }[];
    recommended_actions?: string[];
    approval_required?: boolean;
  } | null;
  sources: Record<string, unknown>[];
  tools: { name: string; status: string; arguments: unknown; result: unknown; authorized: boolean }[];
  citation_coverage: number | null;
  approval_state: string;
  model: string;
  agent_version: string;
};

export default function CopilotPage() {
  const agents = useQuery({ queryKey: ["agents"], queryFn: () => api<Agent[]>("/api/v1/agents") });
  const [slug, setSlug] = useState("customer-support");
  const [input, setInput] = useState(
    "Customer ticket TKT-8841: premature HV-900 valve failure on Platform Bravo. What changed? Has this failed before? Which requirements are affected? What engineering action is recommended?"
  );
  const [run, setRun] = useState<Run | null>(null);
  const mutate = useMutation({
    mutationFn: () => api<Run>("/api/v1/agent-runs", { method: "POST", body: JSON.stringify({ agent_slug: slug, input }) }),
    onSuccess: setRun,
  });

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_360px]">
      <div>
        <h1 className="text-xl font-semibold">Copilot</h1>
        <p className="mt-1 text-sm text-slate-400">
          Agents share the same engineering context. Claims without evidence are marked insufficient. High-impact actions require approval.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          {(agents.data || []).map((a) => (
            <button
              key={a.slug}
              onClick={() => setSlug(a.slug)}
              className={`rounded border px-2 py-1 text-xs ${slug === a.slug ? "border-amber-500 bg-amber-500/15 text-amber-200" : "border-ink-600 text-slate-300"}`}
            >
              {a.name}
            </button>
          ))}
        </div>
        <textarea
          className="mt-4 h-28 w-full rounded border border-ink-600 bg-ink-800 p-3 text-sm"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button
          onClick={() => mutate.mutate()}
          disabled={mutate.isPending}
          className="mt-3 rounded bg-amber-600 px-4 py-2 text-sm font-medium hover:bg-amber-500 disabled:opacity-60"
        >
          {mutate.isPending ? "Running…" : "Run agent"}
        </button>
        {mutate.error && <div className="mt-2 text-sm text-rose-400">{(mutate.error as Error).message}</div>}

        {run && (
          <div className="mt-6 space-y-4">
            <div className="flex items-center gap-2 text-xs text-slate-400">
              <StatusBadge value={run.status} />
              <span>model {run.model || "mock-extractive"}</span>
              <span>agent v{run.agent_version}</span>
              <span>citations {run.citation_coverage ?? "n/a"}</span>
              <span>approval {run.approval_state}</span>
            </div>
            <article className="whitespace-pre-wrap rounded border border-ink-600 bg-ink-800 p-4 text-sm leading-relaxed">
              {run.output?.summary || run.output_text}
            </article>
            {run.output?.claims && run.output.claims.length > 0 && (
              <section>
                <h2 className="text-sm font-semibold">Claims and evidence</h2>
                <div className="mt-2 space-y-2">
                  {run.output.claims.map((c, i) => (
                    <div key={i} className="rounded border border-ink-600 bg-ink-950 p-3 text-sm">
                      <div>{c.claim}</div>
                      <div className="mt-1 text-[11px] text-slate-400">
                        confidence {c.confidence}
                        {c.insufficient_evidence ? " · evidence insufficient" : ""}
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {(c.evidence || []).map((e, j) => (
                          <Link
                            key={j}
                            href={e.document_id ? `/documents/${e.document_id}?chunk=${e.chunk_id || ""}` : "/knowledge"}
                            className="rounded bg-teal-400/10 px-2 py-1 font-mono text-[11px] text-teal-300"
                          >
                            {String(e.revision || e.entity_code || e.document_id || "source")} p.{String(e.page ?? "—")}
                          </Link>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}
            {run.output?.recommended_actions && run.output.recommended_actions.length > 0 && (
              <section>
                <h2 className="text-sm font-semibold">Recommended actions</h2>
                <ul className="mt-2 list-disc pl-5 text-sm text-slate-300">
                  {run.output.recommended_actions.map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
      </div>
      <aside className="space-y-4">
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Tool execution</h2>
          <ol className="mt-3 space-y-2 text-xs">
            {(run?.tools || []).map((t, i) => (
              <li key={i} className="rounded bg-ink-950 p-2">
                <div className="flex justify-between font-mono text-teal-300">
                  <span>{t.name}</span>
                  <StatusBadge value={t.status} />
                </div>
                <pre className="mt-1 max-h-32 overflow-auto text-[10px] text-slate-400">{JSON.stringify(t.arguments, null, 2)}</pre>
              </li>
            ))}
            {!run?.tools?.length && <li className="text-slate-500">No tool calls yet.</li>}
          </ol>
        </section>
        <section className="rounded border border-ink-600 bg-ink-800 p-4">
          <h2 className="text-sm font-semibold">Retrieved sources</h2>
          <ul className="mt-3 space-y-2 text-xs">
            {(run?.sources || []).map((s, i) => (
              <li key={i}>
                <Link className="text-amber-300 hover:underline" href={`/documents/${s.document_id}`}>
                  {String(s.title || s.document_id)} rev {String(s.revision)}
                </Link>
                <div className="text-slate-500">
                  {String(s.retrieval_method)} · page {String(s.page ?? "—")}
                </div>
              </li>
            ))}
          </ul>
        </section>
      </aside>
    </div>
  );
}
