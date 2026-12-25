import { getToken } from "./auth";
import type {
  AnswerResponse,
  Audit,
  ChatMessage,
  DocumentItem,
  DocumentStatus,
  Language,
  LegalSource,
  User,
} from "./types";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers || {});
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!resp.ok) {
    let msg = `Request failed (${resp.status})`;
    try {
      const err = await resp.json();
      msg = err.detail || msg;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  register: (email: string, password: string, full_name: string) =>
    apiFetch<{ access_token: string; user: User }>("/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password, full_name }),
    }),

  login: (email: string, password: string) =>
    apiFetch<{ access_token: string; user: User }>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  listDocuments: () => apiFetch<DocumentItem[]>("/documents"),
  getDocument: (id: string) => apiFetch<DocumentItem>(`/documents/${id}`),
  getDocumentStatus: (id: string) => apiFetch<DocumentStatus>(`/documents/${id}/status`),

  uploadDocument: (file: File, docType: string, jurisdiction: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("doc_type", docType);
    fd.append("jurisdiction", jurisdiction);
    return apiFetch<DocumentItem>("/documents", { method: "POST", body: fd });
  },

  retryDocument: (id: string) => apiFetch<DocumentItem>(`/documents/${id}/retry`, { method: "POST" }),
  deleteDocument: (id: string) => apiFetch<{ deleted: boolean }>(`/documents/${id}`, { method: "DELETE" }),

  getSignedFileUrl: async (id: string): Promise<string> => {
    const data = await apiFetch<{ url: string }>(`/documents/${id}/signed-url`);
    return `${API_BASE}${data.url}`;
  },

  triggerAudit: (id: string) =>
    apiFetch<Audit>(`/documents/${id}/audit`, { method: "POST", body: JSON.stringify({ batch_size: 8 }) }),
  listAudits: (id: string) => apiFetch<Audit[]>(`/documents/${id}/audits`),
  getSignedReportUrl: async (auditId: string): Promise<string> => {
    const data = await apiFetch<{ url: string }>(`/audits/${auditId}/report/signed-url`);
    return `${API_BASE}${data.url}`;
  },

  chat: (id: string, question: string, language: Language) =>
    apiFetch<AnswerResponse>(`/documents/${id}/chat`, {
      method: "POST",
      body: JSON.stringify({ question, language, retrieval_mode: "hybrid_rerank" }),
    }),
  chatHistory: (id: string) => apiFetch<ChatMessage[]>(`/documents/${id}/chat`),

  listPolicySources: (params?: { category?: string; validity_status?: string }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.validity_status) qs.set("validity_status", params.validity_status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiFetch<LegalSource[]>(`/policy/sources${suffix}`);
  },

  getBenchmark: () => apiFetch<Record<string, any>>("/evaluation/benchmark"),
};
