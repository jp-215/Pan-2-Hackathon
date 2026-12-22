import { useCallback, useRef, useState } from "react";
import { api } from "../api/client";
import type { AuditJobStatus, AuditRenderMode } from "../types";

export interface AuditState {
  status: "idle" | "running" | "done" | "error";
  species?: string;
  seed?: number;
  /** While running: the backend's current stage (audit.AUDIT_STAGES). */
  stage?: string;
  job?: AuditJobStatus;
  error?: string;
}

const POLL_MS = 1500;

/** Service hook: start a blind audit (POST /api/audit) and poll the job.
 * A newer audit supersedes an older one still in flight. */
export function useAudit() {
  const [state, setState] = useState<AuditState>({ status: "idle" });
  const generation = useRef(0);

  const start = useCallback(async (species: string, seed: number, mode: AuditRenderMode) => {
    const gen = ++generation.current;
    const set = (s: AuditState) => generation.current === gen && setState(s);
    set({ status: "running", species, seed });
    try {
      const { job_id } = await api.post<{ job_id: string }>("/api/audit", {
        species,
        seed,
        render: mode === "pan2",
        mock: mode === "mock",
      });
      for (;;) {
        const job = await api.get<AuditJobStatus>(`/api/job/${job_id}`);
        if (generation.current !== gen) return;
        if (job.status === "done") return set({ status: "done", species, seed, job });
        if (job.status === "error") return set({ status: "error", species, seed, error: job.error });
        set({ status: "running", species, seed, stage: job.stage ?? undefined });
        await new Promise((r) => setTimeout(r, POLL_MS));
      }
    } catch (e) {
      set({ status: "error", species, seed, error: (e as Error).message });
    }
  }, []);

  return { audit: state, start };
}
