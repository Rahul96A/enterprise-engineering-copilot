"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";

export default function KnowledgePage() {
  const router = useRouter();
  const q = useQuery({
    queryKey: ["entities"],
    queryFn: () => api<Record<string, unknown>[]>("/api/v1/entities"),
  });
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Knowledge graph</h1>
      <DataTable
        columns={[
          { key: "type", label: "Type" },
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "status", label: "Status" },
        ]}
        rows={(q.data || []) as Record<string, unknown>[]}
        onRowClick={(r) => router.push(`/knowledge/${r.id}`)}
      />
    </div>
  );
}
