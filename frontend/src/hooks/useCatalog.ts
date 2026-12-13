import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Catalog } from "../types";

/** Service hook: species catalog, branches, and modelling assumptions. */
export function useCatalog() {
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .get<Catalog>("/api/species")
      .then(setCatalog)
      .catch((e: Error) => setError(e.message));
  }, []);

  return { catalog, error, loading: !catalog && !error };
}
