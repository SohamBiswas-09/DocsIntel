import { useEffect, useState } from "react";
import { getJob } from "../services/documentService.js";

const TERMINAL_STATUSES = new Set(["completed", "failed"]);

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

    async function poll() {
      try {
        const data = await getJob(jobId);
        if (cancelled) return;
        setJob(data);
        setError("");
        if (!TERMINAL_STATUSES.has(data.status)) {
          timerId = window.setTimeout(poll, intervalMs);
        }
      } catch (err) {
        if (cancelled) return;
        setError(
          err?.response?.data?.error?.message || "Failed to poll job status."
        );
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
