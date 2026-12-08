const TIER_STYLES = {
  high: {
    pill: "bg-emerald-50 text-emerald-700 border-emerald-200",
    label: "High",
  },
  review: {
    pill: "bg-amber-50 text-amber-700 border-amber-200",
    label: "Review",
  },
  manual: {
    pill: "bg-rose-50 text-rose-700 border-rose-200",
    label: "Verify",
  },
};

export default function ConfidenceBadge({ confidence, tier }) {
  const pct =
    typeof confidence === "number" ? `${Math.round(confidence * 100)}%` : "—";
  const resolvedTier =
    tier ||
    (confidence >= 0.9 ? "high" : confidence >= 0.7 ? "review" : "manual");
  const style = TIER_STYLES[resolvedTier] || TIER_STYLES.manual;

  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${style.pill}`}
    >
      <span>{pct}</span>
      <span className="opacity-75">· {style.label}</span>
    </span>
  );
}
