import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, Layers } from "lucide-react";
import {
  fetchDocumentFileBlob,
  fetchDocumentPageImageBlob,
} from "../services/documentService.js";

export default function DocumentPreview({
  document,
  ocr,
  fields = [],
  highlightedField = null,
  activePage = 1,
  onPageChange,
  onSelectField,
}) {
  const [pageImageUrl, setPageImageUrl] = useState(null);
  const [overlayMode, setOverlayMode] = useState("fields"); // fields | ocr | off
  const [error, setError] = useState("");
  const [imgDims, setImgDims] = useState({ width: 0, height: 0 });

  const totalPages = Math.max(1, document?.page_count || 1);

  useEffect(() => {
    if (!document?.id) return undefined;
    let active = true;
    let createdUrl = null;
    setPageImageUrl(null);
    setError("");

    fetchDocumentPageImageBlob(document.id, activePage)
      .then((blob) => {
        if (!active) return;
        createdUrl = window.URL.createObjectURL(blob);
        setPageImageUrl(createdUrl);
      })
      .catch(() => {
        if (active) setError("Could not load page preview.");
      });

    return () => {
      active = false;
      if (createdUrl) window.URL.revokeObjectURL(createdUrl);
    };
  }, [document?.id, activePage]);

  async function handleOpenOriginal() {
    if (!document?.id) return;
    try {
      const blob = await fetchDocumentFileBlob(document.id);
      const url = window.URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener,noreferrer");
    } catch {
      setError("Could not open original file.");
    }
  }

  if (!document) return null;

  // Match coordinate space of OCR/field bounding boxes from DocumentPage metadata
  const pageMeta = (document.pages || []).find(
    (p) => p.page_number === activePage
  );
  const coordWidth = pageMeta?.width || imgDims.width || 1000;
  const coordHeight = pageMeta?.height || imgDims.height || 1400;

  const pageFields = fields.filter(
    (f) =>
      Array.isArray(f.source_bbox) &&
      f.source_bbox.length === 4 &&
      (f.source_page || 1) === activePage
  );

  const ocrPage = (ocr?.pages || []).find(
    (p, idx) => (p.page_number || idx + 1) === activePage
  );
  const ocrTokens = (ocrPage?.tokens_json || []).filter(
    (t) => Array.isArray(t.bbox) && t.bbox.length === 4
  );

  return (
    <div className="rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-slate-200 bg-slate-50">
        <div className="flex items-center gap-2 min-w-0">
          <Layers className="h-4 w-4 text-indigo-600 shrink-0" />
          <div className="inline-flex rounded-md border border-slate-200 bg-white p-0.5 text-[11px]">
            {[
              { id: "fields", label: `Fields (${pageFields.length})` },
              { id: "ocr", label: "OCR" },
              { id: "off", label: "Off" },
            ].map((mode) => (
              <button
                key={mode.id}
                type="button"
                onClick={() => setOverlayMode(mode.id)}
                className={`rounded px-2 py-0.5 font-medium transition-colors ${
                  overlayMode === mode.id
                    ? "bg-indigo-600 text-white"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {mode.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex items-center gap-2">
          {totalPages > 1 && onPageChange && (
            <div className="inline-flex items-center gap-1 text-xs text-slate-600">
              <button
                type="button"
                disabled={activePage <= 1}
                onClick={() => onPageChange(activePage - 1)}
                className="rounded border border-slate-200 bg-white p-1 disabled:opacity-40 hover:bg-slate-100"
                aria-label="Previous page"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <span className="px-1 font-medium">
                {activePage}/{totalPages}
              </span>
              <button
                type="button"
                disabled={activePage >= totalPages}
                onClick={() => onPageChange(activePage + 1)}
                className="rounded border border-slate-200 bg-white p-1 disabled:opacity-40 hover:bg-slate-100"
                aria-label="Next page"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={handleOpenOriginal}
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
          >
            Original
            <ExternalLink className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="bg-slate-100 p-3 flex items-center justify-center min-h-[380px]">
        {error ? (
          <p className="text-xs text-rose-600">{error}</p>
        ) : !pageImageUrl ? (
          <p className="text-xs text-slate-500">Rendering page {activePage}...</p>
        ) : (
          <div className="relative inline-block max-w-full rounded border border-slate-200 bg-white shadow-xs overflow-hidden">
            <img
              src={pageImageUrl}
              alt={`${document.original_filename} page ${activePage}`}
              onLoad={(e) =>
                setImgDims({
                  width: e.currentTarget.naturalWidth,
                  height: e.currentTarget.naturalHeight,
                })
              }
              className="block max-h-[540px] w-auto max-w-full select-none"
            />

            {overlayMode !== "off" && coordWidth > 0 && coordHeight > 0 && (
              <svg
                viewBox={`0 0 ${coordWidth} ${coordHeight}`}
                preserveAspectRatio="none"
                className="absolute inset-0 w-full h-full pointer-events-none"
              >
                {overlayMode === "ocr" &&
                  ocrTokens.map((tok, idx) => {
                    const [x1, y1, x2, y2] = tok.bbox;
                    return (
                      <rect
                        key={idx}
                        x={x1}
                        y={y1}
                        width={Math.max(2, x2 - x1)}
                        height={Math.max(2, y2 - y1)}
                        fill="rgba(14, 165, 233, 0.12)"
                        stroke="rgba(14, 165, 233, 0.75)"
                        strokeWidth={Math.max(1, coordWidth * 0.002)}
                      >
                        <title>
                          {tok.text} ({Math.round((tok.confidence || 0) * 100)}%)
                        </title>
                      </rect>
                    );
                  })}

                {overlayMode === "fields" &&
                  pageFields.map((field) => {
                    const [x1, y1, x2, y2] = field.source_bbox;
                    const isHighlighted = highlightedField?.id === field.id;
                    const pad = Math.max(2, coordWidth * 0.004);
                    const strokeW = isHighlighted
                      ? Math.max(2.5, coordWidth * 0.0045)
                      : Math.max(1.2, coordWidth * 0.0022);
                    const strokeColor = !field.is_valid
                      ? "#e11d48"
                      : isHighlighted
                        ? "#4f46e5"
                        : "#10b981";
                    const fillColor = !field.is_valid
                      ? "rgba(225, 29, 72, 0.18)"
                      : isHighlighted
                        ? "rgba(79, 70, 229, 0.24)"
                        : "rgba(16, 185, 129, 0.10)";

                    return (
                      <g
                        key={field.id}
                        className="pointer-events-auto cursor-pointer"
                        onClick={() => onSelectField?.(field)}
                      >
                        <rect
                          x={Math.max(0, x1 - pad)}
                          y={Math.max(0, y1 - pad)}
                          width={Math.max(4, x2 - x1 + pad * 2)}
                          height={Math.max(4, y2 - y1 + pad * 2)}
                          rx={Math.max(2, coordWidth * 0.004)}
                          fill={fillColor}
                          stroke={strokeColor}
                          strokeWidth={strokeW}
                        >
                          <title>
                            {field.field_name}: {String(field.field_value ?? "")}
                          </title>
                        </rect>
                      </g>
                    );
                  })}
              </svg>
            )}
          </div>
        )}
      </div>

      {highlightedField && (
        <div className="px-4 py-2 bg-indigo-50 border-t border-indigo-100 text-xs text-indigo-800 flex items-center justify-between gap-2">
          <span className="truncate">
            Highlighting <strong>{highlightedField.field_name}</strong>
            {highlightedField.source_text
              ? `: "${highlightedField.source_text}"`
              : ""}
          </span>
          <span className="shrink-0 text-indigo-600">
            Page {highlightedField.source_page || 1}
          </span>
        </div>
      )}
    </div>
  );
}
