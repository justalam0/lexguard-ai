"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight, FileText, ShieldCheck, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { getStoredUser } from "@/lib/auth";
import type { DocumentItem, User } from "@/lib/types";
import UploadPanel from "@/components/UploadPanel";

export default function DashboardPage() {
  const [user, setUser] = useState<User | null>(null);
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function loadDocs() {
    setLoading(true);
    setError(null);
    try {
      setDocs(await api.listDocuments());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load documents.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const u = getStoredUser();
    setUser(u);
    if (u) loadDocs();
    else setLoading(false);
  }, []);

  async function handleDelete(id: string) {
    if (!confirm("Delete this document, extracted lines, chunks, and vectors?")) return;
    try {
      await api.deleteDocument(id);
      setDocs((prev) => prev.filter((d) => d.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed.");
    }
  }

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div className="bg-navy-900 text-white rounded-2xl p-6 sm:p-8 flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="max-w-2xl">
          <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-teal-400 mb-2">
            <ShieldCheck className="w-4 h-4" />
            Hybrid RAG • Exact Page &amp; Line Citations • EN / HI
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight mb-2">
            Audit Indian Contracts, Policies &amp; Compliance PDFs
          </h1>
          <p className="text-sm text-slate-300 leading-relaxed">
            Upload rental agreements, employment offer letters, health insurance policies, or circulars. Every risk flag and answer resolves to real PDF line coordinates.
          </p>
        </div>
        {!user && (
          <Link href="/login" className="px-5 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold inline-flex items-center gap-2 shrink-0 self-start md:self-center">
            Get Started <ArrowRight className="w-4 h-4" />
          </Link>
        )}
      </div>

      {!user ? (
        <div className="grid sm:grid-cols-3 gap-4">
          {[
            ["Clause-Level Citations", "PyMuPDF + OCR routing maps every line to exact PDF bounding boxes."],
            ["Full-Clause Risk Audit", "Bounded batch scan across all clauses catches hidden risks outside top-k."],
            ["Fail-Closed Verifier", "Drops fabricated IDs, altered amounts/dates, and conflicting negations."],
          ].map(([title, desc]) => (
            <div key={title} className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
              <h3 className="font-semibold text-sm text-navy-900 mb-1">{title}</h3>
              <p className="text-xs text-slate-600 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      ) : (
        <>
          <UploadPanel onUploaded={() => loadDocs()} />
          {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-4 py-2.5">{error}</div>}

          <div className="bg-white border border-slate-200 rounded-xl shadow-sm overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-navy-900">Your Private Documents ({docs.length})</h2>
              <button type="button" onClick={loadDocs} className="text-xs text-teal-700 hover:underline font-medium">
                Refresh
              </button>
            </div>

            {loading ? (
              <div className="p-8 text-center text-xs text-slate-500">Loading documents...</div>
            ) : docs.length === 0 ? (
              <div className="p-10 text-center text-xs text-slate-500">No documents uploaded yet. Drop a PDF above to start.</div>
            ) : (
              <div className="divide-y divide-slate-100">
                {docs.map((doc) => (
                  <div key={doc.id} className="px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-slate-50">
                    <div className="flex items-start gap-3 min-w-0">
                      <FileText className="w-5 h-5 text-teal-700 shrink-0 mt-0.5" />
                      <div className="min-w-0">
                        <Link href={`/documents/${doc.id}`} className="text-sm font-semibold text-navy-900 hover:text-teal-700 truncate block">
                          {doc.title}
                        </Link>
                        <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500 mt-0.5">
                          <span className="uppercase font-medium px-1.5 py-0.5 bg-slate-100 rounded">{doc.doc_type}</span>
                          <span>{doc.jurisdiction}</span>
                          <span>{doc.page_count} page(s)</span>
                          <span className={`px-1.5 py-0.5 rounded font-medium ${doc.status === "ready" ? "bg-emerald-100 text-emerald-800" : doc.status === "failed" ? "bg-red-100 text-red-800" : "bg-amber-100 text-amber-800"}`}>
                            {doc.status}
                          </span>
                          {doc.has_uncertain_ocr && (
                            <span className="inline-flex items-center gap-0.5 text-amber-700 font-medium">
                              <AlertTriangle className="w-3 h-3" /> OCR uncertain
                            </span>
                          )}
                        </div>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <Link href={`/documents/${doc.id}`} className="px-3 py-1.5 rounded-md bg-navy-900 hover:bg-teal-700 text-white text-xs font-medium inline-flex items-center gap-1">
                        Inspect <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                      <button type="button" onClick={() => handleDelete(doc.id)} className="p-1.5 rounded-md border border-slate-200 text-slate-500 hover:text-red-700 hover:border-red-200" title="Delete document">
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
