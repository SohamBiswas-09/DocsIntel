import { useState } from "react";

export default function OCRViewer({ ocr }) {
  const [selectedPageIdx, setSelectedPageIdx] = useState(0);
  const [viewMode, setViewMode] = useState("text"); // text | tokens

  if (!ocr || !ocr.pages || ocr.pages.length === 0) {
    return (
      <div className="p-6 text-sm text-slate-500">
        No OCR results available for this document yet.
      </div>
    );
  }

  const page = ocr.pages[selectedPageIdx] || ocr.pages[0];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs text-slate-600">
          <span>
            Engine: <strong className="text-slate-800">{page.engine_name}</strong>
          </span>
          <span>·</span>
          <span>
            Avg Conf:{" "}
            <strong className="text-slate-800">
              {Math.round((ocr.avg_confidence || 0) * 100)}%
            </strong>
          </span>
        </div>
        <div className="flex items-center gap-2">
          {ocr.pages.length > 1 && (
            <select
              value={selectedPageIdx}
              onChange={(e) => setSelectedPageIdx(Number(e.target.value))}
              className="rounded-md border border-slate-300 px-2 py-1 text-xs bg-white"
            >
              {ocr.pages.map((p, idx) => (
                <option key={p.id} value={idx}>
                  Page {p.page_number || idx + 1}
                </option>
              ))}
            </select>
          )}
          <div className="inline-flex rounded-lg border border-slate-200 p-0.5 bg-slate-100 text-xs">
            <button
              type="button"
              onClick={() => setViewMode("text")}
              className={`rounded-md px-2.5 py-1 font-medium ${
                viewMode === "text"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600"
              }`}
            >
              Raw Text
            </button>
            <button
              type="button"
              onClick={() => setViewMode("tokens")}
              className={`rounded-md px-2.5 py-1 font-medium ${
                viewMode === "tokens"
                  ? "bg-white text-slate-900 shadow-xs"
                  : "text-slate-600"
              }`}
            >
              Tokens ({(page.tokens_json || []).length})
            </button>
          </div>
        </div>
      </div>

      {viewMode === "text" ? (
        <pre className="max-h-[480px] overflow-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100 whitespace-pre-wrap font-mono">
          {page.raw_text || "(empty OCR output)"}
        </pre>
      ) : (
        <div className="max-h-[480px] overflow-auto rounded-lg border border-slate-200">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead className="bg-slate-50 text-left uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">Text</th>
                <th className="px-3 py-2">BBox [x1, y1, x2, y2]</th>
                <th className="px-3 py-2 text-right">Conf</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(page.tokens_json || []).map((tok, idx) => (
                <tr key={idx}>
                  <td className="px-3 py-1.5 font-mono text-slate-800">
                    {tok.text}
                  </td>
                  <td className="px-3 py-1.5 font-mono text-slate-500">
                    [{(tok.bbox || []).map((v) => Math.round(v)).join(", ")}]
                  </td>
                  <td className="px-3 py-1.5 text-right text-slate-700">
                    {Math.round((tok.confidence || 0) * 100)}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
