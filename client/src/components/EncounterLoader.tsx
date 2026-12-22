import { useEffect, useState } from "react";
import { Kid, Sci } from "../audience";

/** Mirrors application_layer/audit.py AUDIT_STAGES, in order. */
const STAGES: { id: string; kid: (animal: string) => string; sci: string }[] = [
  { id: "profile", kid: (a) => `Getting to know the ${a}`, sci: "Loading the species profile (generated on first use)" },
  { id: "render", kid: () => "Filming the scene", sci: "Simulating, then rendering 3 × 10 s clips with monitor checks — minutes if new, seconds if cached" },
  { id: "frames", kid: () => "Cutting out snapshots", sci: "Sampling 15 frames, one every 2 s of sim time" },
  { id: "agents", kid: () => "Robot detectives are watching", sci: "Three blind vision agents analysing the frames in parallel" },
  { id: "scoring", kid: () => "Checking their answers", sci: "One strict rule engine judges agents and ground truth, then scores" },
];

function useElapsed(): string {
  const [start] = useState(() => Date.now());
  const [now, setNow] = useState(start);
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);
  const s = Math.floor((now - start) / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** The video frame while an encounter is being made: an animated "film set"
 * plus the backend's real stage. Motion stops under prefers-reduced-motion. */
export function EncounterLoader({ animal, stage }: { animal: string; stage?: string }) {
  const elapsed = useElapsed();
  const current = Math.max(0, STAGES.findIndex((s) => s.id === (stage ?? "profile")));

  return (
    <div className="loader" role="status" aria-live="polite">
      <svg className="loader-scene" viewBox="0 0 1344 756" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <rect width="1344" height="756" fill="#9ED3D6" />
        <g className="loader-sun">
          <circle cx="1120" cy="150" r="70" fill="#F2B134" />
        </g>
        <g className="loader-waves">
          <path d="M0 400 Q168 370 336 400 T672 400 T1008 400 T1344 400 T1680 400 T2016 400 T2352 400 T2688 400 V756 H0z" fill="#4FA3A0" />
        </g>
        <g className="loader-waves slow">
          <path d="M0 450 Q168 428 336 450 T672 450 T1008 450 T1344 450 T1680 450 T2016 450 T2352 450 T2688 450 V756 H0z" fill="#7CC2BC" />
        </g>
        <path d="M0 520 Q400 496 760 524 T1344 512 V756 H0z" fill="#E9D3A4" />
      </svg>
      <div className="loader-film top" aria-hidden="true" />
      <div className="loader-film bottom" aria-hidden="true" />
      <div className="loader-rec" aria-hidden="true">
        <i /> REC <code>{elapsed}</code>
      </div>

      <div className="loader-card">
        <div className="loader-title">Making your {animal} encounter</div>
        <ol className="loader-steps">
          {STAGES.map((s, i) => {
            const state = i < current ? "done" : i === current ? "now" : "todo";
            return (
              <li key={s.id} className={`loader-step ${state}`}>
                <span className="loader-mark" aria-hidden="true">
                  {state === "done" ? (
                    <svg viewBox="0 0 16 16" width="14" height="14"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" /></svg>
                  ) : null}
                </span>
                <span>
                  <Kid>{s.kid(animal)}</Kid>
                  <Sci>{s.sci}</Sci>
                </span>
                <span className="sr-only">{state === "done" ? "done" : state === "now" ? "in progress" : "waiting"}</span>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
