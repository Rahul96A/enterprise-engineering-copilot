"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { api, getToken } from "@/lib/api";
import { DataTable } from "@/components/table";
import { StatusBadge } from "@/components/status";

export default function DocumentsPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["documents"],
    queryFn: () => api<{ items: Record<string, unknown>[] }>("/api/v1/documents"),
  });

  async function onUpload(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", file.name);
    const token = getToken();
    const res = await fetch("/api/v1/documents", { method: "POST", headers: token ? { Authorization: `Bearer ${token}` } : {}, body: fd });
    if (!res.ok) throw new Error("Upload failed");
    await qc.invalidateQueries({ queryKey: ["documents"] });
  }

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <h1 className="text-xl font-semibold">Documents</h1>
        <label className="cursor-pointer rounded bg-amber-600 px-3 py-1.5 text-sm">
          Upload
          <input type="file" className="hidden" onChange={(e) => e.target.files && onUpload(e.target.files[0])} />
        </label>
      </div>
      <DataTable
        columns={[
          { key: "title", label: "Title" },
          { key: "filename", label: "File" },
          { key: "classification", label: "Class" },
          { key: "status", label: "Status", render: (r) => <StatusBadge value={String(r.status)} /> },
        ]}
        rows={q.data?.items || []}
        onRowClick={(r) => router.push(`/documents/${r.id}`)}
      />
    </div>
  );
}
