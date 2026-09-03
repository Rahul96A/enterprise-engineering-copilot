"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";

export default function AuditPage() {
  const q = useQuery({
    queryKey: ["audit"],
    queryFn: () => api<{ items: Record<string, unknown>[] }>("/api/v1/audit"),
  });
  if (q.error) return <div className="text-rose-400">Audit log requires audit.read. {(q.error as Error).message}</div>;
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Audit logs</h1>
      <DataTable
        columns={[
          { key: "created_at", label: "Time" },
          { key: "action", label: "Action" },
          { key: "resource_type", label: "Resource" },
          { key: "result", label: "Result" },
          { key: "model", label: "Model" },
        ]}
        rows={q.data?.items || []}
      />
    </div>
  );
}
