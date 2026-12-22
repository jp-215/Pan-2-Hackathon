import { useState } from "react";
import type {
  AuditCompliance,
  AuditReport,
  AuditSample,
  AuditScores,
  Penalty,
  RunSummary,
} from "../types";
import { VideoPlayer } from "./VideoPlayer";

const SEVERITY_LABEL: Record<string, string> = {
  none: "No violation",
  education: "Warning / education",
  state: "State infraction",
  possible_federal: "Potential harassment",
  federal: "Potential federal case",
};

const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)}%`);
const usd = (n: number) => `$${n.toLocaleString("en-US")}`;
const meters = (v: number | null | undefined) => (v == null ? "—" : `${v.toFixed(1)} m`);

/** Blind-audit outcome: the video, what the blind agents concluded, what the
 * sim says really happened, and how well the two agree. */
export function AuditResult({
  report,
  summary,
  speciesName,
}: {
  report: AuditReport;
  summary: RunSummary;
  speciesName: string;
}) {
  const [currentT, setCurrentT] = useState(0);
  const truth = report.ground_truth;
  const pred = report.prediction;

  return (
    <div className="audit">
      <div className="audit-top">
        <div>
          <VideoPlayer summary={summary} onTime={setCurrentT} playToken={0} />
          <FidelityNote fidelity={report.video_fidelity} />
          {report.leaky_video && (
            <p className="error-text" style={{ fontSize: 13 }}>
              Schematic previs draws the simulation's own numbers (distance, buffer, stress) on
              screen, so the agents can read the answers — these scores are not a fair blind test.
              Use realistic video for a real one.
            </p>
          )}
        </div>
        <div>
          {report.scores ? (
            <ScoreTiles scores={report.scores} />
          ) : (
            <div className="audit-status">
              <b>Agents did not run:</b> {report.reason ?? report.status}
              <p className="muted-note">
                The ground truth below is still exact — it comes from the simulation, not the video.
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="verdict-grid">
        <VerdictColumn
          title="Agents concluded (blind — video only)"
          compliance={pred?.compliance}
          empty="No agent verdict."
        />
        <VerdictColumn
          title={`Ground truth (simulation) — ${speciesName}`}
          compliance={truth.compliance}
        />
      </div>

      {report.scores && <Misses scores={report.scores} />}

      <AgentAnalyses report={report} />

      <h4 className="audit-h">Frame by frame: agents vs ground truth</h4>
      <TrackTable truth={truth.track} pred={pred?.track} currentT={currentT} />

      <details className="reveal">
        <summary>Reveal the hidden scenario the simulator generated (seed {report.seed})</summary>
        <ol>
          {report.scenario.plan.map((a, i) => (
            <li key={i}>
              <b>{a.t}s</b> {a.action}
              {a.params?.target_m != null ? ` → ${a.params.target_m} m` : ""}
              {a.params?.speed != null ? ` at ${a.params.speed} m/s` : ""}
            </li>
          ))}
        </ol>
        <small className="muted-note">
          {report.scenario.has_pup ? "Mother with pup · " : ""}
          {report.scenario.has_dog ? "Visitor brought a dog · " : ""}
          {report.scenario.group_size ? `${report.scenario.group_size} friends · ` : ""}
          Random choices use <span className="badge assumption">MODELLING ASSUMPTION</span> odds.
        </small>
      </details>
      <p className="muted-note">{report.disclaimer}</p>
    </div>
  );
}

function ScoreTiles({ scores }: { scores: AuditScores }) {
  const tiles: [string, string, number | null][] = [
    ["Overall agreement", pct(scores.overall), scores.overall],
    ["Human action", pct(scores.action_accuracy), scores.action_accuracy],
    ["Animal behaviour", pct(scores.behavior_accuracy), scores.behavior_accuracy],
    ["Distance ±50%", pct(scores.distance_within_tolerance), scores.distance_within_tolerance],
    ["Violations (F1)", pct(scores.violation_f1), scores.violation_f1],
    ["Verdict", scores.verdict_match ? "match" : "differs", scores.verdict_match ? 1 : 0],
  ];
  return (
    <div className="kpi-row audit-kpis">
      {tiles.map(([label, value, v]) => (
        <div key={label} className={`kpi ${v == null ? "" : v >= 0.8 ? "kpi-ok" : v >= 0.5 ? "kpi-warn" : "kpi-bad"}`}>
          <div className="kpi-value">{value}</div>
          <div className="kpi-label">{label}</div>
        </div>
      ))}
      {scores.distance_mae_m != null && (
        <small className="muted-note">mean distance error {scores.distance_mae_m} m</small>
      )}
    </div>
  );
}

function VerdictColumn({
  title,
  compliance,
  empty,
}: {
  title: string;
  compliance?: AuditCompliance;
  empty?: string;
}) {
  if (!compliance)
    return (
      <div className="verdict">
        <h4>{title}</h4>
        <p className="muted-note">{empty}</p>
      </div>
    );
  const rule = compliance.rule_applied;
  return (
    <div className="verdict">
      <h4>{title}</h4>
      <div className={`outcome-${compliance.severity} verdict-sev`}>
        {SEVERITY_LABEL[compliance.severity] ?? compliance.severity}
      </div>
      <p style={{ margin: "6px 0" }}>{compliance.outcome}</p>
      <small className="muted-note">
        Strict rule: stay ≥ {rule.min_distance_m} m{" "}
        <span className={`badge ${rule.provenance === "sourced" ? "sourced" : "assumption"}`}>
          {rule.provenance === "sourced" ? "SOURCED" : "MODELLING ASSUMPTION"}
        </span>{" "}
        · closest {meters(compliance.closest_approach_m)} · animal{" "}
        {compliance.animal_reacted ? "reacted" : "did not react"}
      </small>
      {compliance.violations.length > 0 && (
        <ul className="violation-list">
          {compliance.violations.map((v, i) => (
            <li key={i}>
              <b>{v.label}</b> <small>{v.t_start}–{v.t_end}s</small>
            </li>
          ))}
        </ul>
      )}
      <Penalties penalties={compliance.penalties} severity={compliance.severity} />
    </div>
  );
}

function Penalties({ penalties, severity }: { penalties: Penalty[]; severity: string }) {
  if (severity === "none") return null;
  if (penalties.length === 0)
    return <p className="muted-note">No fine applies at this severity — a warning is the likely outcome.</p>;
  return (
    <div className="penalties">
      <h5>Potential fine (immediate exposure)</h5>
      {penalties.map((p, i) => (
        <div key={i} className="penalty">
          <div>
            <b>{p.max_usd != null ? `up to ${usd(p.max_usd)}` : "—"}</b>
            {p.per ? <small> per {p.per}</small> : null} · {p.label}{" "}
            {p.source && <span className="badge sourced">SOURCED</span>}
          </div>
          {p.source && <small className="muted-note">{p.source}</small>}
          {p.note && <small className="muted-note"> {p.note}</small>}
        </div>
      ))}
    </div>
  );
}

function Misses({ scores }: { scores: AuditScores }) {
  if (!scores.missed_violations.length && !scores.false_alarms.length) return null;
  return (
    <div className="misses">
      {scores.missed_violations.map((v, i) => (
        <span key={`m${i}`} className="flag">
          missed: {v.label} ({v.t_start}–{v.t_end}s)
        </span>
      ))}
      {scores.false_alarms.map((v, i) => (
        <span key={`f${i}`} className="flag off">
          false alarm: {v.label} ({v.t_start}–{v.t_end}s)
        </span>
      ))}
    </div>
  );
}

function AgentAnalyses({ report }: { report: AuditReport }) {
  const texts = (report.prediction?.track ?? []).flatMap((r) => r.visible_text ?? []);
  const uniqueText = [...new Set(texts)];
  return (
    <div className="agent-grid">
      {Object.entries(report.agents).map(([id, a]) => (
        <div key={id} className="agent-card">
          <h5>{a.label}</h5>
          {a.error ? (
            <p className="error-text">{a.error}</p>
          ) : (
            <p>{a.analysis ?? <span className="muted-note">not run</span>}</p>
          )}
          {id === "scene" && uniqueText.length > 0 && (
            <small>
              Text read in frame: {uniqueText.map((t) => `“${t}”`).join(", ")}
            </small>
          )}
        </div>
      ))}
    </div>
  );
}

function Cell({ p, t, fmt = (v) => String(v ?? "—") }: {
  p: unknown;
  t: unknown;
  fmt?: (v: unknown) => string;
}) {
  const hasPred = p !== undefined && p !== null;
  const same = fmt(p) === fmt(t);
  return (
    <td className={hasPred ? (same ? "cell-ok" : "cell-bad") : ""}>
      <span>{hasPred ? fmt(p) : "—"}</span>
      <small>{fmt(t)}</small>
    </td>
  );
}

function TrackTable({
  truth,
  pred,
  currentT,
}: {
  truth: AuditSample[];
  pred?: AuditSample[];
  currentT: number;
}) {
  const near = (a: number, b: number) => Math.abs(a - b) <= 1.0;
  const distFmt = (v: unknown) => (typeof v === "number" ? `${Math.round(v)} m` : "—");
  const flags = (r?: AuditSample) =>
    r
      ? [r.touching && "touch", r.feeding && "feed", r.dog_harassing && "dog", r.drone && "drone", r.loud_music && "music"]
          .filter(Boolean)
          .join(", ") || "none"
      : undefined;
  return (
    <div style={{ overflowX: "auto" }}>
      <table className="track-table">
        <thead>
          <tr>
            <th>t</th>
            <th>human action</th>
            <th>animal behaviour</th>
            <th>distance</th>
            <th>risk acts</th>
            <th>crowd</th>
          </tr>
        </thead>
        <tbody>
          {truth.map((t, i) => {
            const p = pred?.[i];
            return (
              <tr key={t.t} className={near(currentT, t.t) ? "playing" : ""}>
                <td>{t.t}s</td>
                <Cell p={p?.action} t={t.action} />
                <Cell p={p?.behavior} t={t.behavior} />
                <Cell p={p?.distance_m} t={t.distance_m} fmt={distFmt} />
                <Cell p={flags(p)} t={flags(t)} />
                <Cell p={p?.crowd} t={t.crowd} />
              </tr>
            );
          })}
        </tbody>
      </table>
      <small className="muted-note">
        Large text = agent's reading of the video · small text = ground truth from the simulation.
        Green = agree, red = disagree.
      </small>
    </div>
  );
}

function FidelityNote({ fidelity }: { fidelity: string[] }) {
  if (!fidelity.length) return null;
  const bad = fidelity.filter((f) => f === "unverified").length;
  return (
    <small className="muted-note">
      Video fidelity (monitor):{" "}
      {fidelity.map((f, i) => (
        <span key={i} className={`badge ${f}`}>{f}</span>
      ))}
      {bad > 0 && " — an unverified clip may not show what the sim decided, so agent errors there may be render drift."}
    </small>
  );
}
