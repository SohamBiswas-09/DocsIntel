import { ExternalLink } from "lucide-react";
import { getDocumentFileUrl } from "../services/documentService.js";

export default function DocumentPreview({ document }) {
  if (!document) return null;

  const fileUrl = getDocumentFileUrl(document.id);
  const isPdf = document.mime_type === "application/pdf";

  return (
    <div className="rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden">
      <div className="flex items-center justify-between px-4 py-3 border-b border-slate-200 bg-slate-50">
        <span className="text-xs font-semibold text-slate-700 truncate">
          Original Document ({document.mime_type})
        </span>
        <a
          href={fileUrl}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
        >
          Open
          <ExternalLink className="h-3.5 w-3.5" />
        </a>
      </div>
      <div className="bg-slate-100 p-2 flex items-center justify-center min-h-[380px]">
        {isPdf ? (
          <iframe
            src={fileUrl}
            title={document.original_filename}
            className="w-full h-[460px] rounded border border-slate-200 bg-white"
          />
        ) : (
          <img
            src={fileUrl}
            alt={document.original_filename}
            className="max-h-[460px] w-auto object-contain rounded border border-slate-200 bg-white"
          />
        )}
      </div>
    </div>
  );
}
