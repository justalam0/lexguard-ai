"use client";

import { useEffect, useState } from "react";
import { AlertCircle, Send, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { ChatMessage, Citation, Language } from "@/lib/types";

interface Props {
  documentId: string;
  language: Language;
  initialMessages: ChatMessage[];
  onSelectCitation: (citation: Citation) => void;
  disabled?: boolean;
}

export default function ChatPanel({ documentId, language, initialMessages, onSelectCitation, disabled }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>(initialMessages);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setMessages(initialMessages);
  }, [initialMessages, documentId]);

  async function handleAsk(e: React.FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || loading || disabled) return;
    setError(null);
    setQuestion("");

    setMessages((prev) => [
      ...prev,
      {
        id: `u_${Date.now()}`,
        document_id: documentId,
        role: "user",
        language,
        content: q,
        status: "supported",
        citations: [],
        requires_review: false,
        created_at: new Date().toISOString(),
      },
    ]);
    setLoading(true);
    try {
      const resp = await api.chat(documentId, q, language);
      setMessages((prev) => [
        ...prev,
        {
          id: `a_${Date.now()}`,
          document_id: documentId,
          role: "assistant",
          language: resp.language,
          content: resp.answer_en || resp.answer,
          content_hi: resp.answer_hi,
          status: resp.status,
          citations: resp.citations,
          requires_review: resp.requires_review,
          created_at: new Date().toISOString(),
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to answer question.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col bg-white border border-slate-200 rounded-xl overflow-hidden">
      <div className="px-3.5 py-2.5 bg-slate-50 border-b border-slate-200 flex items-center justify-between text-xs">
        <span className="font-semibold text-navy-900">Document-Scoped Grounded Q&amp;A</span>
        <span className="text-[10px] text-slate-500">Hybrid RAG + Verifier</span>
      </div>

      <div className="overflow-auto p-3 space-y-3 min-h-[260px] max-h-[420px]">
        {messages.length === 0 && (
          <div className="text-xs text-slate-500 bg-slate-50 border border-dashed border-slate-300 rounded-lg p-3">
            Ask a question scoped strictly to this document. If evidence is missing, LexGuard explicitly abstains.
          </div>
        )}

        {messages.map((m) => {
          const shownText = m.role === "assistant" && language === "hi" && m.content_hi ? m.content_hi : m.content;
          return (
            <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-[92%] rounded-lg px-3 py-2 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "bg-navy-900 text-white"
                    : m.status === "abstained"
                    ? "bg-amber-50 border border-amber-200 text-amber-900"
                    : "bg-slate-100 border border-slate-200 text-slate-800"
                }`}
              >
                {m.role === "assistant" && (
                  <div className="flex items-center gap-1 text-[10px] font-semibold uppercase mb-1">
                    {m.status === "abstained" ? (
                      <>
                        <AlertCircle className="w-3 h-3 text-amber-700" />
                        <span className="text-amber-800">Abstained — Insufficient Evidence</span>
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="w-3 h-3 text-emerald-700" />
                        <span className="text-emerald-800">{m.status.replace("_", " ")}</span>
                      </>
                    )}
                  </div>
                )}

                <p className="whitespace-pre-wrap">{shownText}</p>
                {m.role === "assistant" && language === "hi" && m.content_hi && (
                  <p className="mt-1.5 pt-1.5 border-t border-slate-200 text-[10px] text-slate-500 italic">
                    Original EN: {m.content}
                  </p>
                )}

                {m.citations?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {m.citations.map((cit, i) => (
                      <button
                        key={`${m.id}_${i}`}
                        type="button"
                        onClick={() => onSelectCitation(cit)}
                        className="text-[10px] font-medium px-2 py-0.5 rounded bg-white border border-teal-300 text-teal-800 hover:bg-teal-700 hover:text-white transition"
                      >
                        P{cit.page}:L{cit.start_line}-{cit.end_line}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          );
        })}

        {loading && <div className="text-xs text-slate-500 italic">Retrieving &amp; verifying evidence...</div>}
        {error && <div className="text-xs text-red-700 bg-red-50 border border-red-200 rounded px-2.5 py-1.5">{error}</div>}
      </div>

      <form onSubmit={handleAsk} className="p-2.5 border-t border-slate-200 bg-slate-50 flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={disabled || loading}
          placeholder={disabled ? "Wait until document is ready..." : "Ask strictly about this document..."}
          className="flex-1 text-xs border border-slate-300 rounded-md px-3 py-2 bg-white focus:outline-none focus:ring-2 focus:ring-teal-600"
        />
        <button
          type="submit"
          disabled={disabled || loading || !question.trim()}
          className="px-3 py-2 rounded-md bg-teal-700 hover:bg-teal-600 text-white disabled:opacity-40 text-xs font-medium inline-flex items-center gap-1"
        >
          <Send className="w-3.5 h-3.5" />
          Ask
        </button>
      </form>
    </div>
  );
}
