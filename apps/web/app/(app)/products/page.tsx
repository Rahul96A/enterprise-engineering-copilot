"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";

export default function ProductsPage() {
  const router = useRouter();
  const q = useQuery({ queryKey: ["products"], queryFn: () => api<{ items: Record<string, unknown>[] }>("/api/v1/products") });
  return (
    <div>
      <h1 className="mb-4 text-xl font-semibold">Products</h1>
      <DataTable
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
        ]}
        rows={q.data?.items || []}
        onRowClick={(r) => router.push(`/products/${r.id}`)}
      />
    </div>
  );
}
