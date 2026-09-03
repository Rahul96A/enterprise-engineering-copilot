"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Bot,
  ClipboardList,
  FileText,
  GitBranch,
  Headset,
  LayoutDashboard,
  LogOut,
  Network,
  Package,
  Search,
  Settings,
  ShieldAlert,
  FolderKanban,
  ListChecks,
  ScrollText,
  Plug,
} from "lucide-react";
import { clearSession, getStoredUser } from "@/lib/api";
import { useEffect, useState } from "react";

const NAV = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/copilot", label: "Copilot", icon: Bot },
  { href: "/projects", label: "Projects", icon: FolderKanban },
  { href: "/products", label: "Products", icon: Package },
  { href: "/requirements", label: "Requirements", icon: ListChecks },
  { href: "/documents", label: "Documents", icon: FileText },
  { href: "/knowledge", label: "Knowledge", icon: Network },
  { href: "/search", label: "Search", icon: Search },
  { href: "/workflows", label: "Workflows", icon: GitBranch },
  { href: "/agents", label: "Agents", icon: Activity },
  { href: "/tasks", label: "Tasks", icon: ClipboardList },
  { href: "/quality", label: "Quality", icon: ShieldAlert },
  { href: "/support", label: "Customer Support", icon: Headset },
  { href: "/integrations", label: "Integrations", icon: Plug },
  { href: "/admin", label: "Administration", icon: Settings },
  { href: "/audit", label: "Audit Logs", icon: ScrollText },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<ReturnType<typeof getStoredUser>>(null);

  useEffect(() => {
    const u = getStoredUser();
    if (!u) router.replace("/login");
    setUser(u);
  }, [router]);

  return (
    <div className="flex min-h-screen">
      <aside className="flex w-60 shrink-0 flex-col border-r border-ink-600 bg-ink-950">
        <div className="border-b border-ink-600 px-4 py-4">
          <div className="text-[11px] uppercase tracking-[0.2em] text-amber-500">Helios / Engineering</div>
          <div className="mt-1 text-sm font-semibold">Engineering Copilot</div>
        </div>
        <nav className="flex-1 overflow-y-auto px-2 py-3">
          {NAV.map((item) => {
            const active = path === item.href || path.startsWith(item.href + "/");
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`mb-0.5 flex items-center gap-2 rounded px-2.5 py-1.5 text-[13px] ${
                  active ? "bg-amber-500/15 text-amber-200" : "text-slate-300 hover:bg-white/5"
                }`}
              >
                <Icon size={15} />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-ink-600 px-3 py-3 text-xs text-slate-400">
          <div className="truncate">{user?.full_name}</div>
          <div className="truncate text-[11px]">{user?.email}</div>
          <button
            className="mt-2 flex items-center gap-1 text-slate-400 hover:text-white"
            onClick={() => {
              clearSession();
              router.push("/login");
            }}
          >
            <LogOut size={12} /> Sign out
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1 bg-ink-900">
        <header className="flex h-12 items-center justify-between border-b border-ink-600 px-6 text-sm">
          <div className="text-slate-400">Shared engineering context · revision-aware · evidence required</div>
          <div className="font-mono text-[11px] text-teal-300">ENV DEMO · TENANT ISOLATED</div>
        </header>
        <div className="p-6">{children}</div>
      </main>
    </div>
  );
}
