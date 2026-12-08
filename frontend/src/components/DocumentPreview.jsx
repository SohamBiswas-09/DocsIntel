import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { fetchDocumentFileBlob } from "../services/documentService.js";

export default function DocumentPreview({ document }) {
  const [blobUrl, setBlobUrl] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!document?.id) return undefined;
    let active = true;
    let createdUrl = null;

    fetchDocumentFileBlob(document.id)
      .then((blob) => {
        if (!active) return;
        createdUrl = window.URL.createObjectURL(blob);
        setBlobUrl(createdUrl);
        setError("");
      })
      .catch(() => {
        if (active) setError("Could not load document preview.");
      });

    return () => {
      active = false;
      if (createdUrl) window.URL.revokeObjectURL(createdUrl);
    };
  }, [document?.id]);

  if (!document) return null;

  const isPdf = document.mime_type === "application/pdf";

  return (
    <div className="rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200 bg-slate-50">
        <span className="text-xs font-semibold text-slate-700 truncate">
          Original Document ({document.mime_type})
        </span>
        {blobUrl && (
          <a
            href={blobUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
          >
            Open
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
      <div className="bg-slate-100 p-2 flex items-center justify-center min-h-[380px]">
        {error ? (
          <p className="text-xs text-rose-600">{error}</p>
        ) : !blobUrl ? (
          <p className="text-xs text-slate-500">Loading preview...</p>
        ) : isPdf ? (
          <iframe
            src={blobUrl}
            title={document.original_filename}
            className="w-full h-[460px] rounded border border-slate-200 bg-white"
          />
        ) : (
          <img
            src={blobUrl}
            alt={document.original_filename}
            className="max-h-[460px] w-auto object-contain rounded border border-slate-200 bg-white"
          />
        )}
      </div>
    </div>
  );
}
