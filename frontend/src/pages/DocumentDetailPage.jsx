import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Download,
  RefreshCw,
  FileJson,
  FileSpreadsheet,
} from "lucide-react";
import StatusBadge from "../components/StatusBadge.jsx";
import DocumentPreview from "../components/DocumentPreview.jsx";
import ClassificationCard from "../components/ClassificationCard.jsx";
import ExtractedFieldsTable from "../components/ExtractedFieldsTable.jsx";
import OCRViewer from "../components/OCRViewer.jsx";
import {
  downloadDocumentExport,
  getDocument,
  getDocumentClassification,
  getDocumentExtraction,
  getDocumentOCR,
  reprocessDocument,
} from "../services/documentService.js";

export default function DocumentDetailPage() {
  const { id } = useParams();
  const [document, setDocument] = useState(null);
  const [ocr, setOcr] = useState(null);
  const [classification, setClassification] = useState(null);
  const [extraction, setExtraction] = useState(null);
  const [activeTab, setActiveTab] = useState("fields"); // fields | ocr
  const [activePage, setActivePage] = useState(1);
  const [hoveredField, setHoveredField] = useState(null);
  const [selectedField, setSelectedField] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reprocessing, setReprocessing] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const doc = await getDocument(id);
      setDocument(doc);

      const [ocrRes, clsRes, extRes] = await Promise.allSettled([
        getDocumentOCR(id),
        getDocumentClassification(id),
        getDocumentExtraction(id),
      ]);

      setOcr(ocrRes.status === "fulfilled" ? ocrRes.value : null);
      setClassification(clsRes.status === "fulfilled" ? clsRes.value : null);
      setExtraction(extRes.status === "fulfilled" ? extRes.value : null);
    } catch (err) {
      setError(
        err?.response?.data?.error?.message || "Failed to load document."
      );
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleReprocess() {
    setReprocessing(true);
    setError("");
    try {
      await reprocessDocument(id);
      await loadAll();
    } catch (err) {
      setError(
        err?.response?.data?.error?.message || "Could not enqueue reprocessing."
      );
    } finally {
      setReprocessing(false);
    }
  }

  if (loading) {
    return (
      <div className="py-16 text-center text-sm text-slate-500">
        Loading document details...
      </div>
    );
  }

  if (!document) {
    return (
      <div className="space-y-4">
        <Link
          to="/history"
          className="inline-flex items-center gap-1.5 text-sm text-indigo-600"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to History
        </Link>
        <div className="rounded-lg bg-rose-50 border border-rose-200 p-4 text-sm text-rose-700">
          {error || "Document not found."}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link
            to="/history"
            className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-800 mb-2"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to History
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-semibold text-slate-900">
              {document.original_filename}
            </h1>
            <StatusBadge status={document.status} />
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Pages: {document.page_count} · Processing Time:{" "}
            {document.processing_time_ms != null
              ? `${document.processing_time_ms} ms`
              : "—"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() =>
              downloadDocumentExport(
                document.id,
                "json",
                document.original_filename
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <FileJson className="h-4 w-4 text-indigo-600" />
            Export JSON
          </button>
          <button
            type="button"
            onClick={() =>
              downloadDocumentExport(
                document.id,
                "csv",
                document.original_filename
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
            Export CSV
          </button>
          <button
            type="button"
            disabled={reprocessing}
            onClick={handleReprocess}
            className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${reprocessing ? "animate-spin" : ""}`}
            />
            Reprocess
          </button>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5 hidden" />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {document.error_message && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700">
          <strong>Processing Error:</strong> {document.error_message}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <div className="lg:col-span-5 space-y-6">
          <DocumentPreview
            document={document}
            ocr={ocr}
            fields={extraction?.fields || []}
            highlightedField={hoveredField || selectedField}
            activePage={activePage}
            onPageChange={setActivePage}
            onSelectField={(field) => {
              setSelectedField((prev) =>
                prev?.id === field.id ? null : field
              );
              setActiveTab("fields");
            }}
          />
          <ClassificationCard classification={classification} />
        </div>

        <div className="lg:col-span-7 rounded-xl bg-white border border-slate-200 shadow-sm overflow-hidden">
          <div className="flex border-b border-slate-200 px-4 bg-slate-50">
            <button
              type="button"
              onClick={() => setActiveTab("fields")}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                activeTab === "fields"
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              Extracted Fields ({extraction?.field_count ?? 0})
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("ocr")}
              className={`px-4 py-3 text-sm font-medium border-b-2 transition-colors ${
                activeTab === "ocr"
                  ? "border-indigo-600 text-indigo-700"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              OCR &amp; Layout Tokens
            </button>
          </div>
          <div className="p-4">
            {activeTab === "fields" ? (
              <ExtractedFieldsTable
                extraction={extraction}
                highlightedFieldId={(hoveredField || selectedField)?.id || null}
                onHoverField={(field) => {
                  setHoveredField(field);
                  if (field?.source_page && field.source_page !== activePage) {
                    setActivePage(field.source_page);
                  }
                }}
                onSelectField={(field) => {
                  setSelectedField((prev) =>
                    prev?.id === field.id ? null : field
                  );
                  if (field?.source_page && field.source_page !== activePage) {
                    setActivePage(field.source_page);
                  }
                }}
              />
            ) : (
              <OCRViewer ocr={ocr} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
