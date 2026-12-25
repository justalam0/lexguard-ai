"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, BarChart3, CheckCircle2, ShieldAlert } from "lucide-react";
import { api } from "@/lib/api";

interface PipelineMetrics {
  queries: number;
  recall_at_5: number | null;
  recall_at_10: number | null;
  mrr: number | null;
  citation_accuracy: number | null;
  unsupported_claim_rate: number | null;
  abstention_accuracy: number | null;
  faithfulness_proxy: number | null;
  median_latency_ms: number;
  p95_latency_ms: number;
}

interface BenchmarkData {
  generated_at: string;
  author: string;
  notes: string;
  config: {
    version: string;
    no_test_tuning: boolean;
    adapters: Record<string, string>;
  };
  dataset: {
    split_overlap_count: number;
    dev: Record<string, number>;
    test: Record<string, number>;
    hashes: Record<string, string>;
  };
  pipelines: {
    dev: Record<string, PipelineMetrics>;
    test: Record<string, PipelineMetrics>;
  };
  risk_audit: {
    dev: { docs: number; tp: number; fp: number; fn: number; precision: number; recall: number; f1: number; false_positives: string[][]; false_negatives: string[][] };
    test: { docs: number; tp: number; fp: number; fn: number; precision: number; recall: number; f1: number; false_positives: string[][]; false_negatives: string[][] };
  };
  adversarial_verifier: {
    total: number;
    caught: number;
    catch_rate: number;
    cases: { case: string; support_status: string; reason: string; caught: boolean }[];
  };
  ocr_edge: { filename: string; has_uncertain_ocr: boolean; warnings: string[] };
}

function fmt(v: number | null | undefined): string {
  if (v === null || v === undefined) return "N/A";
  return v.toFixed(3);
}

export default function EvaluationPage() {
  const [data, setData] = useState<BenchmarkData | null>(null);
  const [split, setSplit] = useState<"test" | "dev">("test");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getBenchmark()
      .then((res) => setData(res as BenchmarkData))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load benchmark."));
  }, []);

  const rows = data ? Object.entries(data.pipelines[split] || {}) : [];
  const risk = data ? data.risk_audit[split] : null;

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-navy-900 flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-teal-700" />
            Evaluation &amp; Benchmark Results
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Frozen synthetic benchmark — real measured outputs only (no fabricated numbers).
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-slate-300 bg-white overflow-hidden text-xs font-semibold">
          <button
            type="button"
            onClick={() => setSplit("test")}
            className={`px-3 py-1.5 ${split === "test" ? "bg-navy-900 text-white" : "text-slate-600 hover:bg-slate-50"}`}
          >
            Held-out Test
          </button>
          <button
            type="button"
            onClick={() => setSplit("dev")}
            className={`px-3 py-1.5 ${split === "dev" ? "bg-navy-900 text-white" : "text-slate-600 hover:bg-slate-50"}`}
          >
            Dev Split
          </button>
        </div>
      </div>

      {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-lg px-4 py-3">{error}</div>}
      {!data && !error && <div className="text-xs text-slate-500">Loading benchmark data...</div>}

      {data && (
        <>
          <div className="bg-amber-50 border border-amber-200 rounded-xl p-3.5 text-xs text-amber-900 flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
            <div>
              <strong>Honest Limits &amp; No False Numbers:</strong> {data.notes} Split overlap:{" "}
              <code>{data.dataset.split_overlap_count}</code> docs. Generated{" "}
              <code>{new Date(data.generated_at).toLocaleString()}</code>.
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="text-[11px] text-slate-500">Held-out Test Docs</div>
              <div className="text-2xl font-bold text-navy-900">{data.dataset.test.docs}</div>
              <div className="text-[11px] text-slate-500">{data.dataset.test.questions} Q&amp;A pairs</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="text-[11px] text-slate-500">Risk Audit F1 ({split})</div>
              <div className="text-2xl font-bold text-teal-700">{risk ? risk.f1.toFixed(3) : "—"}</div>
              <div className="text-[11px] text-slate-500">
                TP={risk?.tp} / FP={risk?.fp} / FN={risk?.fn}
              </div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="text-[11px] text-slate-500">Adversarial Verifier</div>
              <div className="text-2xl font-bold text-emerald-700">
                {data.adversarial_verifier.caught}/{data.adversarial_verifier.total}
              </div>
              <div className="text-[11px] text-slate-500">Attacks blocked</div>
            </div>
            <div className="bg-white border border-slate-200 rounded-xl p-4">
              <div className="text-[11px] text-slate-500">OCR Edge Handling</div>
              <div className="text-2xl font-bold text-navy-900">
                {data.ocr_edge.has_uncertain_ocr ? "Flagged" : "Unflagged"}
              </div>
              <div className="text-[11px] text-slate-500 truncate">{data.ocr_edge.filename}</div>
            </div>
          </div>

          <section className="bg-white border border-slate-200 rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-navy-900">
                Pipeline Comparison ({split === "test" ? "Held-out Test Split" : "Dev Split"})
              </h2>
              <span className="text-[11px] text-slate-500">
                Embeddings: {data.config.adapters.embedding_provider} • LLM: {data.config.adapters.llm_provider}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="px-4 py-2.5">Architecture</th>
                    <th className="px-3 py-2.5 text-right">Recall@5</th>
                    <th className="px-3 py-2.5 text-right">MRR</th>
                    <th className="px-3 py-2.5 text-right">Citation Acc.</th>
                    <th className="px-3 py-2.5 text-right">Unsupported</th>
                    <th className="px-3 py-2.5 text-right">Abstention</th>
                    <th className="px-3 py-2.5 text-right">Overlap Proxy</th>
                    <th className="px-3 py-2.5 text-right">p95 Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map(([name, m]) => (
                    <tr key={name} className={name === "hybrid_rerank_verify" ? "bg-teal-50/40 font-medium" : ""}>
                      <td className="px-4 py-2.5 font-mono text-navy-900">{name}</td>
                      <td className="px-3 py-2.5 text-right">{fmt(m.recall_at_5)}</td>
                      <td className="px-3 py-2.5 text-right">{fmt(m.mrr)}</td>
                      <td className="px-3 py-2.5 text-right">{fmt(m.citation_accuracy)}</td>
                      <td className="px-3 py-2.5 text-right">{fmt(m.unsupported_claim_rate)}</td>
                      <td className="px-3 py-2.5 text-right">{fmt(m.abstention_accuracy)}</td>
                      <td className="px-3 py-2.5 text-right">{fmt(m.faithfulness_proxy)}</td>
                      <td className="px-3 py-2.5 text-right">{m.p95_latency_ms} ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <div className="grid lg:grid-cols-2 gap-4">
            <section className="bg-white border border-slate-200 rounded-xl p-4 space-y-2.5">
              <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                Adversarial Verifier Checks
              </h2>
              <div className="space-y-2">
                {data.adversarial_verifier.cases.map((c) => (
                  <div key={c.case} className="text-xs border border-slate-200 rounded-lg p-2.5 flex items-start justify-between gap-2">
                    <div>
                      <div className="font-mono font-semibold text-navy-900">{c.case}</div>
                      <div className="text-slate-500 mt-0.5">{c.reason}</div>
                    </div>
                    <span
                      className={`shrink-0 px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                        c.caught ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"
                      }`}
                    >
                      {c.support_status}
                    </span>
                  </div>
                ))}
              </div>
            </section>

            <section className="bg-white border border-slate-200 rounded-xl p-4 space-y-2.5">
              <h2 className="text-sm font-semibold text-navy-900 flex items-center gap-1.5">
                <ShieldAlert className="w-4 h-4 text-amber-600" />
                Risk Audit Error Breakdown ({split})
              </h2>
              {risk && (
                <div className="text-xs space-y-2">
                  <div className="text-slate-600">
                    Precision: <strong>{risk.precision.toFixed(3)}</strong> • Recall:{" "}
                    <strong>{risk.recall.toFixed(3)}</strong> • F1: <strong>{risk.f1.toFixed(3)}</strong>
                  </div>
                  {risk.false_positives.length === 0 && risk.false_negatives.length === 0 ? (
                    <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-3 text-emerald-800">
                      Zero false positives or false negatives on the frozen {split} synthetic documents.
                    </div>
                  ) : (
                    <>
                      {risk.false_positives.map(([d, r]) => (
                        <div key={`fp-${d}-${r}`} className="bg-amber-50 border border-amber-200 rounded-lg p-2.5 text-amber-900">
                          <strong>FP:</strong> <code>{d}</code> flagged <code>{r}</code>
                        </div>
                      ))}
                      {risk.false_negatives.map(([d, r]) => (
                        <div key={`fn-${d}-${r}`} className="bg-red-50 border border-red-200 rounded-lg p-2.5 text-red-900">
                          <strong>FN:</strong> <code>{d}</code> missed <code>{r}</code>
                        </div>
                      ))}
                    </>
                  )}
                </div>
              )}
              <div className="text-[11px] text-slate-500 pt-2 border-t border-slate-100">
                Dataset hashes (SHA-256 prefix): manifest=<code>{data.dataset.hashes.manifest}</code>, config=
                <code>{data.dataset.hashes.config}</code>.
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
