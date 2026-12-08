import { useEffect, useState } from "react";
import { Trash2, RefreshCw } from "lucide-react";
import UploadDropzone from "../components/UploadDropzone.jsx";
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

  async function fetchDocuments() {
    setLoading(true);
    setListError("");
    try {
      const data = await listDocuments({ page: 1, limit: 20 });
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

  async function handleUpload(file, onProgress) {
    const result = await uploadDocument(file, onProgress);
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
          automated OCR, classification, and extraction.
        </p>
      </div>

      <UploadDropzone onUpload={handleUpload} />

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
          <div className="px-6 py-3 text-sm text-red-700 bg-red-50 border-b border-red-100">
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
                  <th className="px-6 py-3">MIME Type</th>
                  <th className="px-6 py-3">Size</th>
                  <th className="px-6 py-3">Pages</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3 font-medium text-slate-900">
                      {doc.original_filename}
                    </td>
                    <td className="px-6 py-3 text-slate-600">{doc.mime_type}</td>
                    <td className="px-6 py-3 text-slate-600">
                      {formatFileSize(doc.file_size_bytes)}
                    </td>
                    <td className="px-6 py-3 text-slate-600">
                      {doc.page_count}
                    </td>
                    <td className="px-6 py-3">
                      <span className="inline-flex items-center rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700">
                        {doc.status}
                      </span>
                    </td>
                    <td className="px-6 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => handleDelete(doc.id)}
                        aria-label={`Delete ${doc.original_filename}`}
                        className="inline-flex items-center text-slate-400 hover:text-red-600"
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
