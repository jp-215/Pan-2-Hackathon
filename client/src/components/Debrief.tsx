import { useState } from "react";
import { api } from "../api/client";
import type { DebriefOut } from "../types";

/** Ranger debrief: on demand, one grounded LLM explanation per finished run
 * (cached server-side by job id). */
export function Debrief({ jobId }: { jobId?: string }) {
  const [debrief, setDebrief] = useState<DebriefOut | null>(null);
  const [state, setState] = useState<"idle" | "loading" | "error">("idle");
  const [error, setError] = useState("");

  if (!jobId) return null;

  const load = () => {
    setState("loading");
    api
      .post<DebriefOut>(`/api/job/${jobId}/debrief`, {})
      .then((d) => {
        setDebrief(d);
        setState("idle");
      })
      .catch((e: Error) => {
        setError(e.message);
        setState("error");
      });
  };

  if (debrief)
    return (
      <div className="debrief">
        {debrief.text.split(/\n{2,}/).map((p, i) => (
          <p key={i}>{p}</p>
        ))}
        <small className="muted-note">
          Grounded in: {debrief.sources.join(" · ")} · worded as potential outcomes — not legal advice.
        </small>
      </div>
    );

  return (
    <div style={{ marginTop: 10 }}>
      <button onClick={load} disabled={state === "loading"}>
        {state === "loading" ? "the ranger is writing…" : "🧑‍✈️ Ranger debrief — what just happened?"}
      </button>
      {state === "error" && <span className="error-text" style={{ marginLeft: 8 }}>{error}</span>}
    </div>
  );
}
