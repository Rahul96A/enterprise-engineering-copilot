"use client";

export default function Error({ error }: { error: Error }) {
  return <div className="text-rose-400">Copilot failed to load: {error.message}</div>;
}
