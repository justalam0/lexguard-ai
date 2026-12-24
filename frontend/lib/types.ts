export type Language = "en" | "hi";

export interface User {
  id: string;
  email: string;
  full_name: string;
}

export interface DocumentItem {
  id: string;
  title: string;
  original_filename: string;
  checksum: string;
  size_bytes: number;
  page_count: number;
  doc_type: string;
  jurisdiction: string;
  status: string;
  progress: number;
  error_message?: string | null;
  job_id?: string | null;
  ocr_pages_count: number;
  has_uncertain_ocr: boolean;
  warnings: string[];
  line_count?: number;
  chunk_count?: number;
}

export interface DocumentStatus {
  document_id: string;
  status: string;
  progress: number;
  warnings: string[];
  error_message?: string | null;
  page_count: number;
  line_count: number;
  chunk_count: number;
  has_uncertain_ocr: boolean;
}

export interface CitationSpan {
  page: number;
  start_line: number;
  end_line: number;
  bboxes?: number[][];
  page_width?: number;
  page_height?: number;
}

export interface Citation {
  citation_id?: string | null;
  evidence_id: string;
  page: number;
  start_line: number;
  end_line: number;
  raw_quote: string;
  bboxes: number[][];
  spans: CitationSpan[];
  ocr_uncertain: boolean;
}

export interface PolicyReference {
  source_key: string;
  authority: string;
  title: string;
  url: string;
  version: string;
  retrieval_date: string;
  validity_status: string;
}

export interface Finding {
  id: string;
  rule_id: string;
  title: string;
  finding_type: string;
  severity: string;
  rationale: string;
  rationale_hi?: string | null;
  evidence_ids: string[];
  citation_ids: string[];
  citations: Citation[];
  raw_quote: string;
  support_status: string;
  verification_reason: string;
  requires_review: boolean;
  policy_comparison?: {
    applicability_status: string;
    reason: string;
    references: PolicyReference[];
    requires_review: boolean;
  } | null;
}

export interface Audit {
  id: string;
  document_id: string;
  status: string;
  clauses_total: number;
  clauses_scanned: number;
  coverage_ratio: number;
  findings_count: number;
  high_risk_count: number;
  dropped_claims_count: number;
  prompt_injection_flags: string[];
  summary: string;
  summary_hi?: string | null;
  disclaimer: string;
  findings: Finding[];
  created_at: string;
}

export interface AnswerResponse {
  status: "supported" | "partially_supported" | "unsupported" | "abstained";
  answer: string;
  answer_en: string;
  answer_hi?: string | null;
  language: Language;
  citations: Citation[];
  requires_review: boolean;
  warnings: string[];
  meta: Record<string, unknown>;
}

export interface ChatMessage {
  id: string;
  document_id: string;
  role: "user" | "assistant";
  language: Language;
  content: string;
  content_hi?: string | null;
  status: string;
  citations: Citation[];
  requires_review: boolean;
  created_at: string;
}

export interface LegalSource {
  id: string;
  source_key: string;
  authority: string;
  title: string;
  url: string;
  jurisdiction: string;
  category: string;
  topic: string;
  version: string;
  checksum: string;
  retrieval_date: string;
  effective_from?: string | null;
  effective_to?: string | null;
  validity_status: "verified" | "superseded" | "unknown";
  summary_text: string;
  review_notes?: string | null;
}
