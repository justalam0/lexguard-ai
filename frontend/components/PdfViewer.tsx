"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, ChevronLeft, ChevronRight, ZoomIn, ZoomOut } from "lucide-react";
import type { Citation } from "@/lib/types";

interface Props {
  fileUrl: string | null;
  activeCitation: Citation | null;
}

export default function PdfViewer({ fileUrl, activeCitation }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<any>(null);
  const [pageNum, setPageNum] = useState(1);
  const [numPages, setNumPages] = useState(0);
  const [scale, setScale] = useState(1.2);
  const [dims, setDims] = useState({ w: 0, h: 0, pdfW: 595, pdfH: 842 });
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!fileUrl) return;
    let cancelled = false;
    setError(null);
    (async () => {
      try {
        const pdfjs = await import("pdfjs-dist");
        // Self-hosted worker in /public — works offline and under strict CSP without CDN dependency.
        pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
        const doc = await pdfjs.getDocument(fileUrl).promise;
        if (!cancelled) {
          setPdfDoc(doc);
          setNumPages(doc.numPages);
          setPageNum(1);
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not load PDF.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [fileUrl]);

  useEffect(() => {
    if (activeCitation && activeCitation.page >= 1 && (!numPages || activeCitation.page <= numPages)) {
      setPageNum(activeCitation.page);
    }
  }, [activeCitation, numPages]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let cancelled = false;
    (async () => {
      try {
        const page = await pdfDoc.getPage(pageNum);
        const viewport = page.getViewport({ scale });
        const base = page.getViewport({ scale: 1.0 });
        const canvas = canvasRef.current;
        if (!canvas || cancelled) return;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        setDims({ w: viewport.width, h: viewport.height, pdfW: base.width, pdfH: base.height });
        await page.render({ canvasContext: ctx, viewport }).promise;
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Render error.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [pdfDoc, pageNum, scale]);

  // Transform saved PDF bounding boxes into viewport highlights (supports multi-page evidence).
  const boxes: { box: number[]; pw: number; ph: number }[] = [];
  if (activeCitation) {
    const spanMatches = (activeCitation.spans || []).filter((s) => s.page === pageNum);
    if (spanMatches.length > 0) {
      for (const s of spanMatches) {
        for (const b of s.bboxes || []) {
          if (b.length === 4) {
            boxes.push({ box: b, pw: s.page_width || dims.pdfW, ph: s.page_height || dims.pdfH });
          }
        }
      }
    } else if (activeCitation.page === pageNum && activeCitation.bboxes?.length) {
      for (const b of activeCitation.bboxes) {
        if (b.length === 4) boxes.push({ box: b, pw: dims.pdfW, ph: dims.pdfH });
      }
    }
  }

  return (
    <div className="bg-slate-800 rounded-xl overflow-hidden flex flex-col border border-slate-700 min-h-[540px]">
      <div className="bg-navy-900 text-white px-3 py-2 flex items-center justify-between text-xs border-b border-navy-700">
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={pageNum <= 1}
            onClick={() => setPageNum((p) => Math.max(1, p - 1))}
            className="p-1 rounded hover:bg-navy-800 disabled:opacity-40"
            aria-label="Previous page"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span>
            Page <strong>{pageNum}</strong> / {numPages || "?"}
          </span>
          <button
            type="button"
            disabled={pageNum >= numPages}
            onClick={() => setPageNum((p) => Math.min(numPages, p + 1))}
            className="p-1 rounded hover:bg-navy-800 disabled:opacity-40"
            aria-label="Next page"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <button type="button" onClick={() => setScale((s) => Math.max(0.7, Number((s - 0.15).toFixed(2))))} className="p-1 rounded hover:bg-navy-800" aria-label="Zoom out">
            <ZoomOut className="w-4 h-4" />
          </button>
          <span>{Math.round(scale * 100)}%</span>
          <button type="button" onClick={() => setScale((s) => Math.min(2.2, Number((s + 0.15).toFixed(2))))} className="p-1 rounded hover:bg-navy-800" aria-label="Zoom in">
            <ZoomIn className="w-4 h-4" />
          </button>
        </div>
      </div>

      {activeCitation && activeCitation.spans?.length > 1 && (
        <div className="bg-amber-950/90 text-amber-100 text-[11px] px-3 py-1.5 flex items-center gap-2 flex-wrap border-b border-amber-800">
          <span>Multi-page evidence:</span>
          {activeCitation.spans.map((sp, i) => (
            <button
              key={i}
              type="button"
              onClick={() => setPageNum(sp.page)}
              className={`px-1.5 py-0.5 rounded border ${
                sp.page === pageNum ? "bg-amber-500 text-navy-950 border-amber-400 font-semibold" : "border-amber-600 hover:bg-amber-900"
              }`}
            >
              Page {sp.page} (L{sp.start_line}-{sp.end_line})
            </button>
          ))}
        </div>
      )}

      <div className="flex-1 overflow-auto p-4 flex justify-center items-start">
        {error ? (
          <div className="bg-amber-50 text-amber-900 border border-amber-200 rounded-lg p-4 text-xs max-w-md flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold mb-1">Inline PDF preview unavailable</p>
              <p className="mb-2">{error}</p>
              {fileUrl && (
                <a href={fileUrl} target="_blank" rel="noreferrer" className="underline text-teal-700 font-medium">
                  Open authorized PDF
                </a>
              )}
            </div>
          </div>
        ) : (
          <div className="relative shadow-2xl bg-white" style={{ width: dims.w || undefined }}>
            <canvas ref={canvasRef} className="block" />
            {dims.w > 0 &&
              boxes.map(({ box, pw, ph }, idx) => {
                const [x0, y0, x1, y1] = box;
                const sx = dims.w / (pw || 595);
                const sy = dims.h / (ph || 842);
                return (
                  <div
                    key={idx}
                    className="citation-highlight"
                    style={{
                      left: `${x0 * sx}px`,
                      top: `${y0 * sy}px`,
                      width: `${Math.max(4, (x1 - x0) * sx)}px`,
                      height: `${Math.max(6, (y1 - y0) * sy)}px`,
                    }}
                  />
                );
              })}
          </div>
        )}
      </div>
    </div>
  );
}
