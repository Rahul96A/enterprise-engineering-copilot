"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export default function IntegrationsPage() {
  const q = useQuery({
    queryKey: ["integrations"],
    queryFn: () => api<Record<string, unknown>[]>("/api/v1/integrations"),
  });
  return (
    <div>
      <h1 className="text-xl font-semibold">Integrations</h1>
      <p className="mt-1 text-sm text-slate-400">
        Filesystem, S3, REST, and Postgres connectors are implemented. SharePoint, Jira, and Email are architected and will not pretend to sync without credentials.
      </p>
      <ul className="mt-4 space-y-2">
        {(q.data || []).map((i) => (
          <li key={String(i.id)} className="rounded border border-ink-600 bg-ink-800 p-3 text-sm">
            <div className="font-semibold">
              {String(i.name)} <span className="font-mono text-xs text-slate-500">{String(i.connector_type)}</span>
            </div>
            <div className="text-xs text-slate-400">
              {String(i.status)} · enabled {String(i.enabled)}
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
