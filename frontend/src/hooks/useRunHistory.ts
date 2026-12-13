import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { RunRecordOut } from "../types";

/** Service hook: persisted run history from the application layer's database. */
export function useRunHistory() {
  const [history, setHistory] = useState<RunRecordOut[]>([]);

  const refresh = useCallback(() => {
    api.get<RunRecordOut[]>("/api/runs?limit=20").then(setHistory).catch(() => {});
  }, []);

  useEffect(refresh, [refresh]);

  return { history, refresh };
}
