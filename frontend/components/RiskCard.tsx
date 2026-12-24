"use client";

import { AlertTriangle, CheckCircle2, ExternalLink, Info, ShieldAlert } from "lucide-react";
import type { Citation, Finding, Language } from "@/lib/types";

interface Props {
  finding: Finding;
  language: Language;
  selected?: boolean;
  onSelectCitation: (citation: Citation) => void;
}

export default function RiskCard({ finding, language, selected, onSelectCitation }: Props) {
  const sevMap: Record<string, string> = {
    high: "bg-red-100 text-red-800 border-red-200",
    medium: "bg-amber-100 text-amber-800 border-amber-200",
    low: "bg-emerald-100 text-emerald-800 border-emerald-200",
  };
  const explanation = language === "hi" && finding.rationale_hi ? finding.rationale_hi : finding.rationale;

  return (
    <div
      className={`border rounded-lg p-3.5 transition ${
        selected ? "border-teal-600 bg-teal-50/40 shadow-sm" : "border-slate-200 bg-white hover:border-slate-300"
      }`}
    >
      <div className="flex items-start justify-between gap-2 mb-1.5">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded border ${sevMap[finding.severity] || sevMap.medium}`}>
            {finding.severity}
          </span>
          <span className="text-[10px] uppercase tracking-wide px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
            {finding.finding_type.replace("_", " ")}
          </span>
          {finding.requires_review && (
            <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
              <ShieldAlert className="w-3 h-3" />
              Review Required
            </span>
          )}
        </div>
        <span className="inline-flex items-center gap-1 text-[10px] text-emerald-700 font-medium shrink-0">
          <CheckCircle2 className="w-3 h-3" />
          {finding.support_status}
        </span>
      </div>

      <h4 className="text-sm font-semibold text-navy-900 mb-1">{finding.title}</h4>
      <p className="text-xs text-slate-700 leading-relaxed mb-2">{explanation}</p>

      {/* Original English source quote is always retained verbatim */}
      <blockquote className="text-[11px] text-slate-600 italic bg-slate-50 border-l-2 border-slate-400 px-2.5 py-1.5 rounded-r mb-2">
        &ldquo;{finding.raw_quote}&rdquo;
      </blockquote>

      <div className="flex flex-wrap items-center gap-1.5 mb-2">
        {finding.citations.map((cit, idx) => (
          <button
            key={cit.citation_id || `${cit.evidence_id}_${idx}`}
            type="button"
            onClick={() => onSelectCitation(cit)}
            className="text-[11px] font-medium px-2 py-1 rounded bg-navy-900 text-white hover:bg-teal-700 transition inline-flex items-center gap-1"
          >
            {cit.spans && cit.spans.length > 1
              ? cit.spans.map((s) => `P${s.page}:L${s.start_line}-${s.end_line}`).join(" + ")
              : `Page ${cit.page}, Lines ${cit.start_line}-${cit.end_line}`}
            {cit.ocr_uncertain && <AlertTriangle className="w-3 h-3 text-amber-300" />}
          </button>
        ))}
      </div>

      {finding.policy_comparison && finding.policy_comparison.references?.length > 0 && (
        <div className="mt-2 pt-2 border-t border-slate-100 text-[11px] text-slate-600 space-y-1">
          <div className="font-semibold text-slate-700 flex items-center gap-1">
            <Info className="w-3 h-3 text-teal-700" />
            Separate Policy Reference ({finding.policy_comparison.applicability_status})
          </div>
          {finding.policy_comparison.references.map((ref) => (
            <div key={ref.source_key} className="bg-slate-50 border border-slate-200 rounded px-2 py-1.5">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-navy-900">{ref.title}</span>
                <a href={ref.url} target="_blank" rel="noreferrer" className="text-teal-700 hover:underline inline-flex items-center gap-0.5 shrink-0">
                  Source <ExternalLink className="w-3 h-3" />
                </a>
              </div>
              <div className="text-[10px] text-slate-500">
                {ref.authority} • v{ref.version} • {ref.validity_status} • retrieved {ref.retrieval_date}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
