import { useCallback, useRef, useState } from "react";
import { api } from "../api/client";
import type { JobStatus, PlannedScenario, RenderMode } from "../types";

export interface BranchRunState {
  key: string; // branch id or "custom"
  status: "running" | "done" | "error";
  jobId?: string;
  summary?: JobStatus["summary"];
  result?: JobStatus["result"];
  error?: string;
}

export interface RunSpec {
  branch?: string;
  scenario?: PlannedScenario;
  label?: string;
}

const POLL_MS = 1200;

/** Service hook: launch one job per branch against the application layer and
 * poll each until done. State is keyed per branch so columns update
 * independently. */
export function useBranchRuns() {
  const [runs, setRuns] = useState<Record<string, BranchRunState>>({});
  const generation = useRef(0);

  const runBranches = useCallback(
    async (species: string, specs: RunSpec[], mode: RenderMode, seed = 42) => {
      const gen = ++generation.current;
      const initial: Record<string, BranchRunState> = {};
      for (const s of specs) {
        initial[s.branch ?? s.label ?? "custom"] = {
          key: s.branch ?? s.label ?? "custom",
          status: "running",
        };
      }
      setRuns(initial);

      await Promise.all(
        specs.map(async (spec) => {
          const key = spec.branch ?? spec.label ?? "custom";
          const update = (patch: Partial<BranchRunState>) => {
            if (generation.current !== gen) return; // a newer batch replaced us
            setRuns((prev) => ({ ...prev, [key]: { ...prev[key], ...patch } }));
          };
          try {
            const { job_id } = await api.post<{ job_id: string }>("/api/run", {
              species,
              branch: spec.branch ?? null,
              scenario: spec.scenario ?? null,
              seed,
              render: mode === "pan2",
              mock: mode === "mock",
              space: mode === "space",
            });
            update({ jobId: job_id });
            for (;;) {
              const job = await api.get<JobStatus>(`/api/job/${job_id}`);
              if (job.status !== "running") {
                update({
                  status: job.status,
                  summary: job.summary,
                  result: job.result,
                  error: job.error,
                });
                return;
              }
              await new Promise((r) => setTimeout(r, POLL_MS));
            }
          } catch (e) {
            update({ status: "error", error: (e as Error).message });
          }
        }),
      );
    },
    [],
  );

  return { runs, runBranches };
}
