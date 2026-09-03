"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";

export default function RequirementsPage() {
  const q = useQuery({
    queryKey: ["requirements"],
    queryFn: () => api<{ items: Record<string, unknown>[] }>("/api/v1/requirements"),
  });
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Requirements</h1>
      <DataTable
        columns={[
          { key: "code", label: "ID" },
          { key: "name", label: "Name" },
          { key: "statement", label: "Statement" },
          { key: "priority", label: "Priority" },
          { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
        ]}
        rows={q.data?.items || []}
      />
    </div>
  );
}
