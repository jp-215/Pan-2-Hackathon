import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AnimalListResponse, SpeciesIntelResponse } from "../types";

/** Service hook: IFAW animal intelligence (MongoDB-backed, scraped directory).
 * Loads the endangered directory once and the per-species intel on change.
 * A 503 (no Mongo, no local cache) degrades to `unavailable` — the UI hides. */
export function useAnimalIntel(speciesId: string) {
  const [directory, setDirectory] = useState<AnimalListResponse | null>(null);
  const [intel, setIntel] = useState<SpeciesIntelResponse | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    api
      .get<AnimalListResponse>("/api/animals?endangered=true")
      .then(setDirectory)
      .catch(() => setUnavailable(true));
  }, []);

  useEffect(() => {
    setIntel(null);
    api
      .get<SpeciesIntelResponse>(`/api/species/${speciesId}/intel`)
      .then(setIntel)
      .catch(() => setUnavailable(true));
  }, [speciesId]);

  return { directory, intel, unavailable };
}
