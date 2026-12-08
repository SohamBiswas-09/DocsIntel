import { useEffect, useState } from "react";
import { getJob } from "../services/documentService.js";

const TERMINAL_STATUSES = new Set(["completed", "failed"]);
const MAX_TRANSIENT_ERRORS = 8;

export function useJobPolling(jobId, { intervalMs = 1500 } = {}) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!jobId) {
      setJob(null);
      setError("");
      return undefined;
    }

    let cancelled = false;
    let timerId = null;
    let consecutiveErrors = 0;

    async function poll() {
      try {
        const data = await getJob(jobId);
        if (cancelled) return;
        consecutiveErrors = 0;
        setJob(data);
        setError("");
        if (!TERMINAL_STATUSES.has(data.status)) {
          timerId = window.setTimeout(poll, intervalMs);
        }
      } catch (err) {
        if (cancelled) return;
        consecutiveErrors += 1;
        if (consecutiveErrors <= MAX_TRANSIENT_ERRORS) {
          setError("Reconnecting to processing worker...");
          timerId = window.setTimeout(poll, 3000);
        } else {
          setError(
            err?.response?.data?.error?.message || "Failed to poll job status."
          );
        }
      }
    }

    poll();

    return () => {
      cancelled = true;
      if (timerId) window.clearTimeout(timerId);
    };
  }, [jobId, intervalMs]);

  return { job, error };
}
