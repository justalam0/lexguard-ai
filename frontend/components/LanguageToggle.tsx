"use client";

import type { Language } from "@/lib/types";

interface Props {
  language: Language;
  onChange: (lang: Language) => void;
}

export default function LanguageToggle({ language, onChange }: Props) {
  return (
    <div className="inline-flex rounded-md border border-slate-300 bg-white p-0.5 text-xs font-medium">
      <button
        type="button"
        onClick={() => onChange("en")}
        className={`px-2.5 py-1 rounded transition ${
          language === "en" ? "bg-navy-900 text-white" : "text-slate-600 hover:text-navy-900"
        }`}
      >
        English
      </button>
      <button
        type="button"
        onClick={() => onChange("hi")}
        className={`px-2.5 py-1 rounded transition ${
          language === "hi" ? "bg-navy-900 text-white" : "text-slate-600 hover:text-navy-900"
        }`}
      >
        हिंदी (Hindi)
      </button>
    </div>
  );
}
