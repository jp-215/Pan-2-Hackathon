import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { PreviewStatus, RenderMode } from "../types";

const POLL_MS = 4000;

/** Habitat-preview hook: selecting a species auto-triggers one ambient render
 * of it in its habitat (cached server-side forever — each species costs render
 * capacity once). `auto` is the user-visible kill switch; mock mode uses the
 * local schematic renderer instead of Reactor. */
export function usePreview(speciesId: string, auto: boolean, mode: RenderMode) {
  const [preview, setPreview] = useState<PreviewStatus | null>(null);
  const requested = useRef<Set<string>>(new Set());

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const apply = (p: PreviewStatus) => {
      if (cancelled) return;
      setPreview(p);
      if (p.status === "running") timer = setTimeout(poll, POLL_MS);
    };

    const trigger = () => {
      if (!auto || requested.current.has(speciesId)) return;
      requested.current.add(speciesId);
      api
        .post<PreviewStatus>(`/api/preview/${speciesId}?mock=${mode === "mock"}`, {})
        .then(apply)
        .catch((e: ApiError) =>
          apply({ species_id: speciesId, status: "error", error: e.message }),
        );
    };

    const poll = () => {
      api
        .get<PreviewStatus>(`/api/preview/${speciesId}`)
        .then((p) => {
          // Render when there is none — or upgrade a schematic mock preview to
          // a hosted render when we're not in mock mode (the server replaces it).
          const needsUpgrade =
            p.status === "ready" && p.renderer === "mock_previs" && mode !== "mock";
          if (p.status === "none" || needsUpgrade) trigger();
          if (p.status !== "none") apply(p);
        })
        .catch((e: Error) =>
          apply({ species_id: speciesId, status: "error", error: e.message }),
        );
    };

    setPreview(null);
    poll();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [speciesId, auto, mode]);

  return preview;
}
