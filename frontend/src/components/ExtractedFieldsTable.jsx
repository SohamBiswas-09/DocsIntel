import { AlertTriangle, CheckCircle2, Crosshair, XCircle } from "lucide-react";
import ConfidenceBadge from "./ConfidenceBadge.jsx";

function formatFieldValue(value) {
  if (value === null || value === undefined) return "—";
  if (Array.isArray(value)) {
    if (value.length === 0) return "—";
    if (typeof value[0] === "object") {
      return (
        <ul className="space-y-1 text-xs">
          {value.map((item, idx) => (
            <li
              key={idx}
              className="rounded bg-slate-50 px-2 py-1 border border-slate-200"
            >
              {Object.entries(item)
                .filter(([, v]) => v !== null && v !== "")
                .map(([k, v]) => `${k}: ${v}`)
                .join(" · ")}
            </li>
          ))}
        </ul>
      );
    }
    return value.join(", ");
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

export default function ExtractedFieldsTable({
  extraction,
  highlightedFieldId = null,
  onHoverField,
  onSelectField,
}) {
  if (!extraction) {
    return (
      <div className="p-6 text-sm text-slate-500">
        Information extraction has not completed for this document yet.
      </div>
    );
  }

  const { fields = [], missing_required_fields: missing = [] } = extraction;

  return (
    <div className="space-y-4">
      {missing.length > 0 && (
        <div className="flex items-start gap-2 rounded-lg bg-amber-50 border border-amber-200 p-3 text-xs text-amber-800">
          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
          <div>
            <span className="font-semibold">Missing required fields: </span>
            {missing.join(", ")}
          </div>
        </div>
      )}

      {fields.length === 0 ? (
        <div className="p-6 text-center text-sm text-slate-500">
          No structured fields extracted for this document type.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-medium uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Field</th>
                <th className="px-4 py-3">Value</th>
                <th className="px-4 py-3">Confidence</th>
                <th className="px-4 py-3">Validation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {fields.map((field) => {
                const lowConf = field.confidence_tier !== "high";
                const hasBbox =
                  Array.isArray(field.source_bbox) &&
                  field.source_bbox.length === 4;
                const isActive = highlightedFieldId === field.id;

                return (
                  <tr
                    key={field.id}
                    onMouseEnter={() => onHoverField?.(field)}
                    onMouseLeave={() => onHoverField?.(null)}
                    onClick={() => onSelectField?.(field)}
                    className={`transition-colors ${
                      hasBbox ? "cursor-pointer" : ""
                    } ${
                      isActive
                        ? "bg-indigo-50/80 ring-1 ring-inset ring-indigo-300"
                        : !field.is_valid
                          ? "bg-rose-50/40 hover:bg-rose-50/70"
                          : lowConf
                            ? "bg-amber-50/30 hover:bg-amber-50/60"
                            : "hover:bg-slate-50"
                    }`}
                  >
                    <td className="px-4 py-3 align-top">
                      <div className="flex items-center gap-1.5">
                        <p className="font-medium text-slate-900">
                          {field.field_name}
                        </p>
                        {hasBbox && (
                          <Crosshair
                            className={`h-3.5 w-3.5 shrink-0 ${
                              isActive ? "text-indigo-600" : "text-slate-300"
                            }`}
                            title="Hover or click to highlight on document"
                          />
                        )}
                      </div>
                      {field.source_text && (
                        <p
                          className="mt-1 text-xs text-slate-400 truncate max-w-[200px]"
                          title={field.source_text}
                        >
                          Source (p.{field.source_page || 1}): &ldquo;
                          {field.source_text}&rdquo;
                        </p>
                      )}
                    </td>
                    <td className="px-4 py-3 align-top text-slate-800">
                      {formatFieldValue(field.field_value)}
                    </td>
                    <td className="px-4 py-3 align-top whitespace-nowrap">
                      <ConfidenceBadge
                        confidence={field.confidence}
                        tier={field.confidence_tier}
                      />
                    </td>
                    <td className="px-4 py-3 align-top">
                      {field.is_valid ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                          <CheckCircle2 className="h-4 w-4" />
                          Valid
                        </span>
                      ) : (
                        <div className="space-y-1">
                          <span className="inline-flex items-center gap-1 text-xs font-medium text-rose-700">
                            <XCircle className="h-4 w-4" />
                            Invalid
                          </span>
                          {(field.validation_errors || []).map((err, idx) => (
                            <p key={idx} className="text-xs text-rose-600">
                              {err}
                            </p>
                          ))}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
