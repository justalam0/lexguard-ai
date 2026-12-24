"use client";

import { AlertTriangle, CheckCircle2, Loader2, XCircle } from "lucide-react";

interface Props {
  status: string;
  progress: number;
  warnings?: string[];
  errorMessage?: string | null;
  onRetry?: () => void;
}

export default function ProcessingStatus({ status, progress, warnings = [], errorMessage, onRetry }: Props) {
  const ready = status === "ready" || status === "complete";
  const failed = status === "failed";

  return (
    <div className="bg-white border border-slate-200 rounded-lg p-3.5">
      <div className="flex items-center justify-between gap-2 mb-1.5">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide">
          {ready && <CheckCircle2 className="w-4 h-4 text-emerald-600" />}
          {failed && <XCircle className="w-4 h-4 text-red-600" />}
          {!ready && !failed && <Loader2 className="w-4 h-4 text-teal-600 animate-spin" />}
          <span className={failed ? "text-red-700" : ready ? "text-emerald-700" : "text-teal-700"}>{status}</span>
        </div>
        <span className="text-xs text-slate-500">{progress}%</span>
      </div>

      <div className="w-full h-1.5 bg-slate-100 rounded-full overflow-hidden">
        <div
          className={`h-full transition-all duration-300 ${failed ? "bg-red-500" : ready ? "bg-emerald-500" : "bg-teal-600"}`}
          style={{ width: `${Math.max(4, progress)}%` }}
        />
      </div>

      {errorMessage && (
        <div className="mt-2 flex items-center justify-between gap-2 text-xs text-red-700 bg-red-50 border border-red-200 rounded px-2.5 py-1.5">
          <span>{errorMessage}</span>
          {onRetry && (
            <button type="button" onClick={onRetry} className="underline font-semibold shrink-0">
              Retry
            </button>
          )}
        </div>
      )}

      {warnings.length > 0 && (
        <div className="mt-2 space-y-1">
          {warnings.map((w, i) => (
            <div key={i} className="flex items-start gap-1.5 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>{w}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
