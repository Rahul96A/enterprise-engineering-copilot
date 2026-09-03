"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";

export default function AdminPage() {
  const health = useQuery({ queryKey: ["admin-health"], queryFn: () => api<Record<string, unknown>>("/api/v1/admin/health") });
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/users") });
  return (
    <div className="space-y-6">
      <h1 className="text-xl font-semibold">Administration</h1>
      {health.error && <div className="text-sm text-rose-400">Admin health requires admin.manage. {(health.error as Error).message}</div>}
      {health.data && (
        <pre className="rounded border border-ink-600 bg-ink-800 p-4 text-xs">{JSON.stringify(health.data, null, 2)}</pre>
      )}
      {users.data && (
        <section>
          <h2 className="mb-2 text-sm font-semibold">Users</h2>
          <ul className="space-y-1 text-sm">
            {users.data.map((u) => (
              <li key={String(u.id)}>
                {String(u.full_name)} <span className="text-slate-500">{String(u.email)}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
