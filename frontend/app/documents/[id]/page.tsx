"use client";

import { useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Download, MessageSquare, Play, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";
import type { Audit, ChatMessage, Citation, DocumentItem } from "@/lib/types";
import ProcessingStatus from "@/components/ProcessingStatus";
import RiskCard from "@/components/RiskCard";
import PdfViewer from "@/components/PdfViewer";
import EvidencePanel from "@/components/EvidencePanel";
import ChatPanel from "@/components/ChatPanel";

export default function DocumentDetailPage() {
  const params = useParams();
  const docId = String(params.id);

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const [audit, setAudit] = useState<Audit | null>(null);
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [activeTab, setActiveTab] = useState<"audit" | "chat">("audit");
  const [sevFilter, setSevFilter] = useState("all");
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const [runningAudit, setRunningAudit] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadWorkspace = useCallback(async () => {
    try {
      const [d, signedUrl, audits, history] = await Promise.all([
        api.getDocument(docId),
        api.getSignedFileUrl(docId),
        api.listAudits(docId),
        api.chatHistory(docId),
      ]);
      setDoc(d);
      setFileUrl(signedUrl);
      if (audits.length > 0) setAudit(audits[0]);
      setChatHistory(history);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load document workspace.");
    }
  }, [docId]);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  // Refresh short-lived signed PDF URL every 4 minutes (TTL is 5 minutes) so long sessions never hit 401.
  useEffect(() => {
    if (!fileUrl) return;
    const interval = setInterval(async () => {
      try {
        setFileUrl(await api.getSignedFileUrl(docId));
      } catch {
        // ignore transient refresh failure; next tick retries
      }
    }, 240_000);
    return () => clearInterval(interval);
  }, [docId, fileUrl]);

  // Poll status with exponential backoff while document is still processing.
  useEffect(() => {
    if (!doc || doc.status === "ready" || doc.status === "failed") return;
    let attempt = 0;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      attempt += 1;
      try {
        const st = await api.getDocumentStatus(docId);
        if (st.status === "ready" || st.status === "failed") {
          await loadWorkspace();
          return;
        }
        setDoc((prev) => (prev ? { ...prev, status: st.status, progress: st.progress, warnings: st.warnings } : prev));
      } catch {
        // ignore transient error
      }
      timer = setTimeout(poll, Math.min(8000, 1200 * Math.pow(1.4, attempt)));
    };
    timer = setTimeout(poll, 1200);
    return () => clearTimeout(timer);
  }, [doc, docId, loadWorkspace]);

  async function handleRunAudit() {
    setError(null);
    setRunningAudit(true);
    try {
      setAudit(await api.triggerAudit(docId));
      setActiveTab("audit");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit failed.");
    } finally {
      setRunningAudit(false);
    }
  }

  async function handleRetry() {
    try {
      await api.retryDocument(docId);
      await loadWorkspace();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Retry failed.");
    }
  }

  async function handleDownloadReport() {
    if (!audit) return;
    setError(null);
    try {
      const url = await api.getSignedReportUrl(audit.id);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export audit report.");
    }
  }

  const findings = (audit?.findings || []).filter((f) => sevFilter === "all" || f.severity === sevFilter);

  return (
    <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-5 space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="min-w-0">
          <Link href="/" className="text-xs text-slate-500 hover:text-navy-900 inline-flex items-center gap-1 mb-1">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to documents
          </Link>
          <h1 className="text-lg font-bold text-navy-900 truncate">{doc?.title || "Loading..."}</h1>
          {doc && <p className="text-xs text-slate-500">{doc.doc_type.toUpperCase()} • {doc.jurisdiction} • {doc.page_count} page(s)</p>}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={handleRunAudit} disabled={!doc || doc.status !== "ready" || runningAudit} className="px-3.5 py-1.5 rounded-md bg-teal-700 hover:bg-teal-600 text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-40">
            <Play className="w-3.5 h-3.5" />
            {runningAudit ? "Auditing all clauses..." : audit ? "Re-run Full Audit" : "Run Risk Audit"}
          </button>
          {audit && (
            <button type="button" onClick={handleDownloadReport} className="px-3.5 py-1.5 rounded-md border border-navy-900 text-navy-900 hover:bg-slate-100 text-xs font-semibold inline-flex items-center gap-1.5">
              <Download className="w-3.5 h-3.5" /> Export PDF Report
            </button>
          )}
        </div>
      </div>

      {doc && <ProcessingStatus status={doc.status} progress={doc.progress} warnings={doc.warnings} errorMessage={doc.error_message} onRetry={handleRetry} />}
      {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-3.5 py-2">{error}</div>}

      <div className="grid lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-5 space-y-3">
          <div className="flex border-b border-slate-200">
            <button type="button" onClick={() => setActiveTab("audit")} className={`px-4 py-2 text-xs font-semibold inline-flex items-center gap-1.5 border-b-2 transition ${activeTab === "audit" ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500 hover:text-navy-900"}`}>
              <ShieldAlert className="w-4 h-4" /> Risk Audit ({audit?.findings_count ?? 0})
            </button>
            <button type="button" onClick={() => setActiveTab("chat")} className={`px-4 py-2 text-xs font-semibold inline-flex items-center gap-1.5 border-b-2 transition ${activeTab === "chat" ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500 hover:text-navy-900"}`}>
              <MessageSquare className="w-4 h-4" /> Grounded Q&amp;A
            </button>
          </div>

          {activeTab === "audit" ? (
            <div className="space-y-3">
              {audit ? (
                <>
                  <div className="bg-white border border-slate-200 rounded-lg p-3.5 text-xs space-y-2">
                    <div className="grid grid-cols-3 gap-2 text-center">
                      <div className="bg-slate-50 rounded p-2">
                        <div className="text-lg font-bold text-navy-900">{Math.round(audit.coverage_ratio * 100)}%</div>
                        <div className="text-[10px] text-slate-500">Coverage ({audit.clauses_scanned}/{audit.clauses_total})</div>
                      </div>
                      <div className="bg-red-50 rounded p-2">
                        <div className="text-lg font-bold text-red-700">{audit.high_risk_count}</div>
                        <div className="text-[10px] text-red-700">High Risk</div>
                      </div>
                      <div className="bg-emerald-50 rounded p-2">
                        <div className="text-lg font-bold text-emerald-700">{audit.dropped_claims_count}</div>
                        <div className="text-[10px] text-emerald-700">Dropped</div>
                      </div>
                    </div>
                    <p className="text-slate-700 leading-relaxed">{audit.summary}</p>
                    <p className="text-[10px] text-amber-800 bg-amber-50 border border-amber-200 rounded px-2 py-1">{audit.disclaimer}</p>
                  </div>

                  <div className="flex items-center gap-1.5 text-xs">
                    {["all", "high", "medium", "low"].map((sev) => (
                      <button key={sev} type="button" onClick={() => setSevFilter(sev)} className={`px-2.5 py-1 rounded-full capitalize border ${sevFilter === sev ? "bg-navy-900 text-white border-navy-900" : "bg-white text-slate-600 border-slate-300"}`}>
                        {sev}
                      </button>
                    ))}
                  </div>

                  <div className="space-y-2.5 max-h-[560px] overflow-auto pr-1">
                    {findings.length === 0 ? (
                      <div className="text-xs text-slate-500 bg-white border border-slate-200 rounded-lg p-4">No findings match this filter.</div>
                    ) : (
                      findings.map((f) => (
                        <RiskCard key={f.id} finding={f} selected={activeCitation?.evidence_id === f.evidence_ids[0]} onSelectCitation={setActiveCitation} />
                      ))
                    )}
                  </div>
                </>
              ) : (
                <div className="bg-white border border-dashed border-slate-300 rounded-xl p-6 text-center text-xs text-slate-500">
                  Click <strong>Run Risk Audit</strong> to scan all clauses and attach verified flags.
                </div>
              )}
            </div>
          ) : (
            <ChatPanel documentId={docId} initialMessages={chatHistory} onSelectCitation={setActiveCitation} disabled={!doc || doc.status !== "ready"} />
          )}

          <EvidencePanel citation={activeCitation} />
        </div>

        <div className="lg:col-span-7 sticky top-16">
          <PdfViewer fileUrl={fileUrl} activeCitation={activeCitation} />
        </div>
      </div>
    </div>
  );
}
