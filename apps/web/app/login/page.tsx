"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { login, setSession } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("emma.reed@helios.example");
  const [password, setPassword] = useState("ChangeMe!Engineering1");
  const [org, setOrg] = useState("helios");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await login(email, password, org);
      setSession(res.access_token, res.user);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-ink-950">
      <form onSubmit={onSubmit} className="w-full max-w-md rounded border border-ink-600 bg-ink-800 p-8 shadow-2xl">
        <div className="text-[11px] uppercase tracking-[0.25em] text-amber-500">Enterprise</div>
        <h1 className="mt-2 text-2xl font-semibold">Engineering Copilot</h1>
        <p className="mt-2 text-sm text-slate-400">
          Sign in to the shared engineering context layer. Tenant isolation is enforced server-side.
        </p>
        <label className="mt-6 block text-xs text-slate-400">Email</label>
        <input className="mt-1 w-full rounded border border-ink-600 bg-ink-950 px-3 py-2 text-sm" value={email} onChange={(e) => setEmail(e.target.value)} />
        <label className="mt-4 block text-xs text-slate-400">Password</label>
        <input type="password" className="mt-1 w-full rounded border border-ink-600 bg-ink-950 px-3 py-2 text-sm" value={password} onChange={(e) => setPassword(e.target.value)} />
        <label className="mt-4 block text-xs text-slate-400">Organization slug</label>
        <input className="mt-1 w-full rounded border border-ink-600 bg-ink-950 px-3 py-2 text-sm" value={org} onChange={(e) => setOrg(e.target.value)} />
        {error && <div className="mt-3 text-sm text-rose-400">{error}</div>}
        <button disabled={busy} className="mt-6 w-full rounded bg-amber-600 py-2 text-sm font-medium text-white hover:bg-amber-500 disabled:opacity-60">
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <p className="mt-4 text-[11px] leading-relaxed text-slate-500">
          Demo engineer: Rahul Madhav — emma.reed@helios.example / ChangeMe!Engineering1 / helios.
        </p>
      </form>
    </div>
  );
}
