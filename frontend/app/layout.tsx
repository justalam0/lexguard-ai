import type { Metadata } from "next";
import "./globals.css";
import Navbar from "@/components/Navbar";

export const metadata: Metadata = {
  title: "LexGuard AI — Citation-Grounded Legal & Policy Auditor",
  description: "AI Policy & Contract Auditor for Indian legal documents with Hybrid RAG, page/line citations, and EN/HI explanations. Built by Mohd Mehtab Alam.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen flex flex-col font-sans antialiased">
        <Navbar />
        <main className="flex-1">{children}</main>
        <footer className="bg-navy-900 text-slate-400 text-[11px] py-4 px-6 border-t border-navy-700 mt-10">
          <div className="max-w-7xl mx-auto flex flex-col sm:flex-row items-center justify-between gap-2">
            <span>LexGuard AI • Citation-Grounded Legal &amp; Policy Intelligence System</span>
            <span>Built by Mohd Mehtab Alam • Screening aid only — NOT legal advice.</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
