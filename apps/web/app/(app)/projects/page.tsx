"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";

export default function ProjectsPage() {
  const q = useQuery({ queryKey: ["projects"], queryFn: () => api<{ items: Record<string, unknown>[] }>("/api/v1/projects") });
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Projects</h1>
      <DataTable
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
        ]}
        rows={q.data?.items || []}
      />
    </div>
  );
}
