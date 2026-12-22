"use client";

import { useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface HealthResponse {
  status: string;
  app: string;
  version: string;
  author: string;
  database: string;
}

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(setHealth)
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <main className="max-w-3xl mx-auto px-6 py-16 space-y-6">
      <div className="bg-slate-900 text-white rounded-2xl p-8 space-y-2">
        <p className="text-xs uppercase tracking-widest text-teal-400 font-semibold">
          Day 01 / Foundation &amp; Dataset
        </p>
        <h1 className="text-3xl font-bold tracking-tight">LexGuard AI</h1>
        <p className="text-slate-300 text-sm">
          Citation-Grounded Legal &amp; Policy Intelligence System — Built by{" "}
          <strong>Mohd Mehtab Alam</strong>
        </p>
      </div>

      <section className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm space-y-2">
        <h2 className="text-sm font-semibold text-slate-900">Backend Health Check</h2>
        {health && (
          <div className="text-sm text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg p-3">
            Status: <strong>{health.status}</strong> | DB: <strong>{health.database}</strong> |
            Version: <code>{health.version}</code> | Author: {health.author}
          </div>
        )}
        {error && (
          <div className="text-sm text-amber-800 bg-amber-50 border border-amber-200 rounded-lg p-3">
            Backend not reachable at <code>{API_BASE}/health</code> ({error}). Start FastAPI to verify.
          </div>
        )}
        {!health && !error && <p className="text-xs text-slate-500">Checking backend health...</p>}
      </section>
    </main>
  );
}
