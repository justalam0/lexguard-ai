"use client";

import { useEffect, useState } from "react";
import { ExternalLink, Scale } from "lucide-react";
import { api } from "@/lib/api";
import type { LegalSource } from "@/lib/types";

export default function PolicySourcesPage() {
  const [sources, setSources] = useState<LegalSource[]>([]);
  const [category, setCategory] = useState("");
  const [statusFilter, setStatusFilter] = useState("");

  useEffect(() => {
    api
      .listPolicySources({ category: category || undefined, validity_status: statusFilter || undefined })
      .then(setSources)
      .catch(() => setSources([]));
  }, [category, statusFilter]);

  const badge = (st: string) =>
    st === "verified" ? "bg-emerald-100 text-emerald-800 border-emerald-200" : st === "superseded" ? "bg-red-100 text-red-800 border-red-200" : "bg-amber-100 text-amber-800 border-amber-200";

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 flex items-center gap-2">
            <Scale className="w-5 h-5 text-teal-700" /> Curated Official Policy Sources
          </h1>
          <p className="text-xs text-slate-600 mt-0.5">Indexed separately from private uploads with version, retrieval date, checksum &amp; validity status.</p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="border border-slate-300 rounded-md px-2.5 py-1.5 bg-white">
            <option value="">All Categories</option>
            <option value="rental">Rental</option>
            <option value="employment">Employment</option>
            <option value="insurance">Insurance</option>
            <option value="compliance">Compliance</option>
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="border border-slate-300 rounded-md px-2.5 py-1.5 bg-white">
            <option value="">All Statuses</option>
            <option value="verified">Verified</option>
            <option value="unknown">Unknown</option>
            <option value="superseded">Superseded</option>
          </select>
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        {sources.map((src) => (
          <div key={src.id} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded border ${badge(src.validity_status)}`}>{src.validity_status}</span>
              <span className="text-[10px] text-slate-500 uppercase">{src.category} • v{src.version}</span>
            </div>
            <h3 className="text-sm font-semibold text-navy-900">{src.title}</h3>
            <p className="text-xs text-slate-700 leading-relaxed">{src.summary_text}</p>
            <div className="text-[10px] text-slate-500 flex flex-wrap gap-x-3 gap-y-1 pt-1 border-t border-slate-100">
              <span>{src.authority}</span>
              <span>Retrieved: {src.retrieval_date}</span>
              {src.effective_from && <span>Effective: {src.effective_from}</span>}
            </div>
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-mono text-slate-400">sha256:{src.checksum.slice(0, 12)}...</span>
              <a href={src.url} target="_blank" rel="noreferrer" className="text-teal-700 hover:underline inline-flex items-center gap-1 font-medium">
                Official Portal <ExternalLink className="w-3 h-3" />
              </a>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
