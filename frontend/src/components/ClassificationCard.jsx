import ConfidenceBadge from "./ConfidenceBadge.jsx";

export default function ClassificationCard({ classification }) {
  if (!classification) {
    return (
      <div className="rounded-xl bg-white border border-slate-200 p-5 text-sm text-slate-500">
        Classification has not completed for this document yet.
      </div>
    );
  }

  const probs = Object.entries(classification.class_probabilities || {}).sort(
    (a, b) => b[1] - a[1]
  );
  const topTerms =
    classification.explanation_json?.top_contributing_terms || [];

  return (
    <div className="rounded-xl bg-white border border-slate-200 shadow-sm p-5 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
            Predicted Document Class
          </p>
          <p className="mt-1 text-lg font-semibold capitalize text-slate-900">
            {classification.predicted_class}
          </p>
        </div>
        <ConfidenceBadge confidence={classification.confidence} />
      </div>

      <div className="space-y-2">
        <p className="text-xs font-medium text-slate-500">
          Class Probabilities
        </p>
        {probs.map(([cls, prob]) => {
          const pct = Math.round(prob * 100);
          const isTop = cls === classification.predicted_class;
          return (
            <div key={cls} className="space-y-1">
              <div className="flex justify-between text-xs">
                <span
                  className={`capitalize ${
                    isTop ? "font-semibold text-slate-900" : "text-slate-600"
                  }`}
                >
                  {cls}
                </span>
                <span className="text-slate-600">{pct}%</span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-slate-100 overflow-hidden">
                <div
                  className={`h-full rounded-full ${
                    isTop ? "bg-indigo-600" : "bg-slate-300"
                  }`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>

      {topTerms.length > 0 && (
        <div>
          <p className="text-xs font-medium text-slate-500 mb-1.5">
            Top Contributing Terms
          </p>
          <div className="flex flex-wrap gap-1.5">
            {topTerms.map((term) => (
              <span
                key={term}
                className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-700"
              >
                {term}
              </span>
            ))}
          </div>
        </div>
      )}

      <p className="text-xs text-slate-400">
        Model: {classification.model_name} ({classification.model_version})
      </p>
    </div>
  );
}
