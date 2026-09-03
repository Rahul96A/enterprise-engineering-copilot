"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";

export default function QualityPage() {
  const ncrs = useQuery({ queryKey: ["ncrs"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/quality/ncrs") });
  const ecos = useQuery({ queryKey: ["ecos"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/quality/ecos") });
  return (
    <div className="space-y-8">
      <div>
        <h1 className="mb-4 text-xl font-semibold">Quality — NCRs</h1>
        <DataTable
          columns={[
            { key: "code", label: "NCR" },
            { key: "name", label: "Name" },
            { key: "severity", label: "Severity" },
            { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
            { key: "summary", label: "Summary" },
          ]}
          rows={ncrs.data || []}
        />
      </div>
      <div>
        <h2 className="mb-4 text-xl font-semibold">Engineering changes</h2>
        <DataTable
          columns={[
            { key: "code", label: "ECO" },
            { key: "name", label: "Name" },
            { key: "reason", label: "Reason" },
            { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
          ]}
          rows={ecos.data || []}
        />
      </div>
    </div>
  );
}
