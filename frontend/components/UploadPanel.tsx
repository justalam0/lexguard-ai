"use client";

import { useRef, useState } from "react";
import { ShieldAlert, UploadCloud } from "lucide-react";
import { api } from "@/lib/api";

interface Props {
  onUploaded: (documentId: string) => void;
}

export default function UploadPanel({ onUploaded }: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [docType, setDocType] = useState("rental");
  const [jurisdiction, setJurisdiction] = useState("India");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleFile(file: File | null) {
    if (!file) return;
    setError(null);
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Please select a valid PDF file (.pdf).");
      return;
    }
    if (file.size > 20 * 1024 * 1024) {
      setError("File exceeds the 20 MB maximum size limit.");
      return;
    }
    setUploading(true);
    try {
      const created = await api.uploadDocument(file, docType, jurisdiction);
      onUploaded(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-5 shadow-sm">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <h2 className="text-base font-semibold text-navy-900">Upload Legal or Policy PDF</h2>
          <p className="text-xs text-slate-500">Max 20 MB, up to 100 pages. Stored privately inside your account.</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            className="text-xs border border-slate-300 rounded-md px-2.5 py-1.5 bg-white"
            aria-label="Document type"
          >
            <option value="rental">Rental / Lease</option>
            <option value="employment">Employment Offer</option>
            <option value="insurance">Health Insurance</option>
            <option value="compliance">RBI / SEBI / Tax Circular</option>
          </select>
          <input
            type="text"
            value={jurisdiction}
            onChange={(e) => setJurisdiction(e.target.value)}
            placeholder="Jurisdiction"
            className="text-xs border border-slate-300 rounded-md px-2.5 py-1.5 w-32"
            aria-label="Jurisdiction"
          />
        </div>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          handleFile(e.dataTransfer.files?.[0] || null);
        }}
        onClick={() => inputRef.current?.click()}
        className={`border-2 border-dashed rounded-lg p-8 text-center cursor-pointer transition ${
          dragging ? "border-teal-600 bg-teal-50" : "border-slate-300 hover:border-teal-600 bg-slate-50"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf,.pdf"
          className="hidden"
          onChange={(e) => handleFile(e.target.files?.[0] || null)}
        />
        <UploadCloud className="w-8 h-8 mx-auto text-teal-700 mb-2" />
        <p className="text-sm font-medium text-slate-800">
          {uploading ? "Uploading, parsing & indexing..." : "Drag & drop a PDF here, or click to browse"}
        </p>
        <p className="text-[11px] text-slate-500 mt-1 flex items-center justify-center gap-1">
          <ShieldAlert className="w-3.5 h-3.5 text-amber-600" />
          Use synthetic or redacted contracts when testing external LLM providers.
        </p>
      </div>

      {error && (
        <div className="mt-3 text-xs text-red-700 bg-red-50 border border-red-200 rounded-md px-3 py-2">{error}</div>
      )}
    </div>
  );
}
