import { useCallback, useState } from "react";
import { api } from "../api/client";
import type { PlannedScenario } from "../types";

/** Service hook: free-text "what if" -> timed action plan (reviewed by the
 * user before running — the plan never auto-executes). */
export function usePlanner() {
  const [scenario, setScenario] = useState<PlannedScenario | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const plan = useCallback(async (species: string, text: string) => {
    setLoading(true);
    setError(null);
    try {
      setScenario(await api.post<PlannedScenario>("/api/plan", { species, text }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  const reset = useCallback(() => setScenario(null), []);

  return { scenario, loading, error, plan, reset };
}
