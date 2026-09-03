"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";
import Link from "next/link";

export default function SupportPage() {
  const q = useQuery({ queryKey: ["tickets"], queryFn: () => api<Record<string, unknown>[]>("/api/v1/support/tickets") });
  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-semibold">Customer support</h1>
        <Link href="/copilot" className="text-sm text-amber-400">
          Analyze with Support Agent →
        </Link>
      </div>
      <DataTable
        columns={[
          { key: "code", label: "Ticket" },
          { key: "name", label: "Subject" },
          { key: "severity", label: "Severity" },
          { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
          { key: "body", label: "Body" },
        ]}
        rows={q.data || []}
      />
    </div>
  );
}
