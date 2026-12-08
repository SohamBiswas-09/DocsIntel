import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Trash2, RefreshCw, Loader2, ArrowRight } from "lucide-react";
import UploadDropzone from "../components/UploadDropzone.jsx";
import StatusBadge from "../components/StatusBadge.jsx";
import { useJobPolling } from "../hooks/useJobPolling.js";
import {
  deleteDocument,
  listDocuments,
  uploadDocument,
} from "../services/documentService.js";

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export default function UploadPage() {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [activeJobId, setActiveJobId] = useState(null);
  const [activeDocId, setActiveDocId] = useState(null);

  const { job: polledJob, error: pollError } = useJobPolling(activeJobId);

  async function fetchDocuments() {
    setLoading(true);
    setListError("");
    try {
      const data = await listDocuments({ page: 1, limit: 15 });
      setDocuments(data.items || []);
    } catch (err) {
      setListError(
        err?.response?.data?.error?.message || "Could not load recent uploads."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetchDocuments();
  }, []);

  useEffect(() => {
    if (
      polledJob &&
      (polledJob.status === "completed" || polledJob.status === "failed")
    ) {
      fetchDocuments();
    }
  }, [polledJob]);

  async function handleUpload(file, onProgress) {
    const result = await uploadDocument(file, onProgress);
    setActiveJobId(result.job_id);
    setActiveDocId(result.document.id);
    await fetchDocuments();
    return result;
  }

  async function handleDelete(documentId) {
    try {
      await deleteDocument(documentId);
      setDocuments((prev) => prev.filter((doc) => doc.id !== documentId));
    } catch (err) {
      setListError(
        err?.response?.data?.error?.message || "Failed to delete document."
      );
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold text-slate-900">
          Upload Document
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Upload invoices, receipts, resumes, or academic certificates for
          automated OCR, ML classification, and structured field extraction.
        </p>
      </div>

      <UploadDropzone onUpload={handleUpload} />

      {activeJobId && (
        <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            {polledJob?.status !== "completed" &&
              polledJob?.status !== "failed" && (
                <Loader2 className="h-5 w-5 animate-spin text-indigo-600" />
              )}
            <div>
              <p className="text-sm font-semibold text-slate-900">
                Processing Job Status
              </p>
              <p className="text-xs text-slate-500 mt-0.5">
                Stage:{" "}
                <strong className="text-slate-700">
                  {polledJob?.current_stage || "queued"}
                </strong>{" "}
                · Attempts: {polledJob?.attempts ?? 0}/
                {polledJob?.max_attempts ?? 3}
              </p>
              {pollError && (
                <p className="text-xs text-rose-600 mt-1">{pollError}</p>
              )}
              {polledJob?.error_message && (
                <p className="text-xs text-rose-600 mt-1">
                  {polledJob.error_message}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3">
            <StatusBadge status={polledJob?.status || "queued"} />
            {activeDocId && (
              <Link
                to={`/documents/${activeDocId}`}
                className="inline-flex items-center gap-1 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
              >
                View Document
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            )}
          </div>
        </section>
      )}

      <section className="rounded-xl bg-white border border-slate-200 shadow-sm">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
          <h2 className="text-base font-semibold text-slate-900">
            Recent Uploads
          </h2>
          <button
            type="button"
            onClick={fetchDocuments}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-600 hover:text-slate-900"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {listError && (
          <div className="px-6 py-3 text-sm text-rose-700 bg-rose-50 border-b border-rose-100">
            {listError}
          </div>
        )}

        {loading ? (
          <div className="px-6 py-8 text-center text-sm text-slate-500">
            Loading documents...
          </div>
        ) : documents.length === 0 ? (
          <div className="px-6 py-8 text-center text-sm text-slate-500">
            No documents uploaded yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Filename</th>
                  <th className="px-6 py-3">Type</th>
                  <th className="px-6 py-3">Size</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3 font-medium text-slate-900">
                      <Link
                        to={`/documents/${doc.id}`}
                        className="hover:text-indigo-600"
                      >
                        {doc.original_filename}
                      </Link>
                    </td>
                    <td className="px-6 py-3 capitalize text-slate-600">
                      {doc.predicted_doc_type || "—"}
                    </td>
                    <td className="px-6 py-3 text-slate-600">
                      {formatFileSize(doc.file_size_bytes)}
                    </td>
                    <td className="px-6 py-3">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="px-6 py-3 text-right space-x-3">
                      <Link
                        to={`/documents/${doc.id}`}
                        className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
                      >
                        Inspect
                      </Link>
                      <button
                        type="button"
                        onClick={() => handleDelete(doc.id)}
                        aria-label={`Delete ${doc.original_filename}`}
                        className="inline-flex items-center text-slate-400 hover:text-rose-600 align-middle"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
