import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FileText,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Gauge,
  Upload,
  ArrowRight,
} from "lucide-react";
import StatusBadge from "../components/StatusBadge.jsx";
import {
  getDashboardStats,
  listDocuments,
} from "../services/documentService.js";

function formatDuration(ms) {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}

export default function DashboardPage() {
  const [stats, setStats] = useState(null);
  const [recentDocs, setRecentDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const [statsData, docsData] = await Promise.all([
          getDashboardStats(),
          listDocuments({ page: 1, limit: 8 }),
        ]);
        if (!active) return;
        setStats(statsData);
        setRecentDocs(docsData.items || []);
      } catch (err) {
        if (!active) return;
        setError(
          err?.response?.data?.error?.message ||
            "Unable to load dashboard metrics."
        );
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, []);

  const kpis = [
    {
      label: "Total Documents",
      value: stats?.total_documents ?? 0,
      icon: FileText,
      tone: "text-indigo-600 bg-indigo-50",
    },
    {
      label: "Processed",
      value: stats?.processed_documents ?? 0,
      icon: CheckCircle2,
      tone: "text-emerald-600 bg-emerald-50",
    },
    {
      label: "Processing / Queued",
      value: stats?.processing_documents ?? 0,
      icon: Clock,
      tone: "text-amber-600 bg-amber-50",
    },
    {
      label: "Failed",
      value: stats?.failed_documents ?? 0,
      icon: AlertTriangle,
      tone: "text-rose-600 bg-rose-50",
    },
    {
      label: "Avg Processing Time",
      value: formatDuration(stats?.avg_processing_time_ms),
      icon: Gauge,
      tone: "text-sky-600 bg-sky-50",
    },
  ];

  const docTypeEntries = Object.entries(stats?.by_document_type || {});

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-600">
            Real-time overview of document classification and information
            extraction.
          </p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700"
        >
          <Upload className="h-4 w-4" />
          Upload Document
        </Link>
      </div>

      {error && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="rounded-xl bg-white border border-slate-200 shadow-sm p-5"
            >
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium text-slate-500">
                  {kpi.label}
                </p>
                <span className={`rounded-lg p-2 ${kpi.tone}`}>
                  <Icon className="h-4 w-4" />
                </span>
              </div>
              <p className="mt-3 text-2xl font-semibold text-slate-900">
                {loading ? "…" : kpi.value}
              </p>
            </div>
          );
        })}
      </section>

      {docTypeEntries.length > 0 && (
        <section className="rounded-xl bg-white border border-slate-200 shadow-sm p-5">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">
            Classified Document Breakdown
          </h2>
          <div className="flex flex-wrap gap-3">
            {docTypeEntries.map(([docType, count]) => (
              <div
                key={docType}
                className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-2 text-sm"
              >
                <span className="capitalize font-medium text-slate-800">
                  {docType}
                </span>
                <span className="ml-2 font-semibold text-indigo-600">
                  {count}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}

      <section className="rounded-xl bg-white border border-slate-200 shadow-sm">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-200">
          <h2 className="text-base font-semibold text-slate-900">
            Recent Documents
          </h2>
          <Link
            to="/history"
            className="inline-flex items-center gap-1 text-xs font-medium text-indigo-600 hover:text-indigo-800"
          >
            View all
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {loading ? (
          <div className="px-6 py-8 text-center text-sm text-slate-500">
            Loading recent documents...
          </div>
        ) : recentDocs.length === 0 ? (
          <div className="px-6 py-10 text-center text-sm text-slate-500">
            No documents processed yet.{" "}
            <Link to="/upload" className="text-indigo-600 font-medium underline">
              Upload your first document
            </Link>
            .
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-left text-xs font-medium uppercase text-slate-500">
                <tr>
                  <th className="px-6 py-3">Filename</th>
                  <th className="px-6 py-3">Type</th>
                  <th className="px-6 py-3">Status</th>
                  <th className="px-6 py-3">Processing Time</th>
                  <th className="px-6 py-3 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {recentDocs.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="px-6 py-3 font-medium text-slate-900">
                      {doc.original_filename}
                    </td>
                    <td className="px-6 py-3 capitalize text-slate-600">
                      {doc.predicted_doc_type || "—"}
                    </td>
                    <td className="px-6 py-3">
                      <StatusBadge status={doc.status} />
                    </td>
                    <td className="px-6 py-3 text-slate-600">
                      {formatDuration(doc.processing_time_ms)}
                    </td>
                    <td className="px-6 py-3 text-right">
                      <Link
                        to={`/documents/${doc.id}`}
                        className="text-xs font-medium text-indigo-600 hover:text-indigo-800"
                      >
                        Inspect →
                      </Link>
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
