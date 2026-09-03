"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";

export default function TasksPage() {
  const q = useQuery({ queryKey: ["tasks"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/tasks") });
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Tasks</h1>
      <DataTable
        columns={[
          { key: "title", label: "Title" },
          { key: "priority", label: "Priority" },
          { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
          { key: "entity_type", label: "Entity" },
        ]}
        rows={q.data || []}
      />
    </div>
  );
}
