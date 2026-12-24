"use client";

import { AlertTriangle, FileSearch } from "lucide-react";
import type { Citation } from "@/lib/types";

interface Props {
  citation: Citation | null;
}

export default function EvidencePanel({ citation }: Props) {
  if (!citation) {
    return (
      <div className="bg-white border border-dashed border-slate-300 rounded-lg p-4 text-xs text-slate-500 flex items-center gap-2">
        <FileSearch className="w-4 h-4 text-slate-400" />
        Click any citation badge to inspect the verbatim source text and highlight it on the PDF.
      </div>
    );
  }

  return (
    <div className="bg-white border border-teal-200 rounded-lg p-3.5 shadow-sm">
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <span className="text-[11px] font-bold text-teal-800 uppercase tracking-wide">
          Evidence • {citation.evidence_id}
        </span>
        <span className="text-[11px] text-slate-600 font-medium">
          Page {citation.page}, Lines {citation.start_line}–{citation.end_line}
        </span>
      </div>
      {citation.ocr_uncertain && (
        <div className="mb-2 flex items-center gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          OCR confidence is uncertain on this span — verify against the PDF image.
        </div>
      )}
      <pre className="text-xs text-slate-700 whitespace-pre-wrap font-sans bg-slate-50 border border-slate-200 rounded p-2.5 max-h-40 overflow-auto">
        {citation.raw_quote}
      </pre>
    </div>
  );
}
