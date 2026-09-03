export function DataTable({
  columns,
  rows,
  onRowClick,
}: {
  columns: { key: string; label: string; render?: (row: Record<string, unknown>) => React.ReactNode }[];
  rows: Record<string, unknown>[];
  onRowClick?: (row: Record<string, unknown>) => void;
}) {
  return (
    <div className="overflow-hidden rounded border border-ink-600">
      <table className="w-full text-left text-sm">
        <thead className="bg-ink-950 text-[11px] uppercase tracking-wide text-slate-400">
          <tr>
            {columns.map((c) => (
              <th key={c.key} className="px-3 py-2 font-medium">
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td className="px-3 py-8 text-center text-slate-500" colSpan={columns.length}>
                No records
              </td>
            </tr>
          )}
          {rows.map((row, i) => (
            <tr
              key={String(row.id || i)}
              onClick={() => onRowClick?.(row)}
              className={`border-t border-ink-600 ${onRowClick ? "cursor-pointer hover:bg-white/5" : ""}`}
            >
              {columns.map((c) => (
                <td key={c.key} className="px-3 py-2 align-top text-slate-200">
                  {c.render ? c.render(row) : String(row[c.key] ?? "—")}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
