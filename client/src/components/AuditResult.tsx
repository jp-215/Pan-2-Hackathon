import { Kid, Sci } from "../audience";
import type { AuditState } from "../hooks/useAudit";
import type {
  AuditCompliance,
  AuditRenderMode,
  AuditReport,
  AuditSample,
  AuditScores,
  Penalty,
  SimResult,
} from "../types";
import { EncounterLoader } from "./EncounterLoader";
import { VideoPlayer } from "./VideoPlayer";

const SEVERITY: Record<string, { label: string; kid: string; tone: string }> = {
  none: { label: "No violation", kid: "They followed the rules!", tone: "ok" },
  education: { label: "Warning / education", kid: "Too close — they'd get a warning.", tone: "warn" },
  state: { label: "State infraction", kid: "That breaks a state law.", tone: "bad" },
  possible_federal: { label: "Potential harassment", kid: "They bothered the animal — that's against the law.", tone: "warn" },
  federal: { label: "Potential federal case", kid: "That's a serious wildlife crime.", tone: "bad" },
};

const pct = (v: number | null | undefined) => (v == null ? "—" : `${Math.round(v * 100)}%`);
const usd = (n: number) => `$${n.toLocaleString("en-US")}`;
const meters = (v: number | null | undefined) => (v == null ? "—" : `${v.toFixed(1)} m`);

// ---------------------------------------------------------------------------
// Section 2 · the encounter video
// ---------------------------------------------------------------------------

export function EncounterSection({
  audit,
  speciesName,
  mode,
  onMode,
  onStart,
  onRoll,
  onTime,
  currentT,
}: {
  audit: AuditState;
  speciesName: string;
  mode: AuditRenderMode;
  onMode: (m: AuditRenderMode) => void;
  onStart: () => void;
  onRoll: () => void;
  onTime: (t: number) => void;
  currentT: number;
}) {
  const job = audit.job;
  const report = job?.audit;
  const running = audit.status === "running";

  return (
    <div className="split">
      <div className="split-main">
        {audit.status === "done" && job?.summary && report ? (
          <>
            <div className="video-frame">
              <VideoPlayer summary={job.summary} onTime={onTime} playToken={0} />
            </div>
            {report.leaky_video && (
              <p className="callout warn">
                This schematic preview draws the simulation's own numbers on screen, so the agents
                can read the answers — use realistic video for a fair blind test.
              </p>
            )}
            <ClipChain report={report} clips={job.summary.clips.map((c) => c.entry)} />
            {job.result && (
              <DistanceChart result={job.result} buffer={report.ground_truth.compliance.rule_applied.min_distance_m} currentT={currentT} />
            )}
          </>
        ) : (
          <div className={`video-frame ${running ? "" : "placeholder"}`}>
            {running ? (
              <EncounterLoader animal={speciesName} stage={audit.stage} />
            ) : audit.status === "error" ? (
              <p className="error-text">{audit.error}</p>
            ) : (
              <button className="primary big" onClick={onStart}>
                Generate an encounter with the {speciesName}
              </button>
            )}
          </div>
        )}
      </div>

      <aside className="split-side">
        <div className="sticker dark">
          <div className="eyebrow sun">{audit.seed != null ? `Encounter #${audit.seed}` : "How it works"}</div>
          <h3>A random visitor, a real rule</h3>
          <ol className="steps">
            <li>
              <b>Roll the dice</b> <Kid>We make up what the visitor does.</Kid>
              <Sci>A seeded random plan — repeatable from its encounter number.</Sci>
            </li>
            <li>
              <b>Simulate</b> <Kid>The computer works out what really happens.</Kid>
              <Sci>Distance, stress and crowd every 0.5 s: the ground truth.</Sci>
            </li>
            <li>
              <b>Make the video</b> <Kid>An AI turns it into a movie.</Kid>
              <Sci>Three chained 10 s clips plus an “hours later” clip.</Sci>
            </li>
            <li>
              <b>Blind agents watch</b> <Kid>Robot detectives watch without knowing the answer.</Kid>
              <Sci>15 frames, never shown the plan, timeline or rule.</Sci>
            </li>
            <li>
              <b>Score</b> <Kid>We check if the detectives got it right.</Kid>
              <Sci>One strict rule engine judges both the agents and the truth.</Sci>
            </li>
          </ol>
          <label className="mode-select">
            Video
            <select value={mode} onChange={(e) => onMode(e.target.value as AuditRenderMode)}>
              <option value="pan2">realistic (hosted, cached)</option>
              <option value="mock">schematic preview (free)</option>
              <option value="dry">replay existing only</option>
            </select>
          </label>
          <button className="sun-button" onClick={onRoll} disabled={running}>
            {audit.status === "idle" ? "Start an encounter" : "Roll a new encounter"}
          </button>
        </div>
        {report && <ScriptReveal report={report} />}
      </aside>
    </div>
  );
}

function ClipChain({ report, clips }: { report: AuditReport; clips: string[] }) {
  return (
    <div className="clip-chain">
      {clips.map((c, i) => {
        const status = report.video_fidelity[i] ?? "unscored";
        return (
          <div key={c} className={`clip-card clip-${status}`}>
            <b>Clip {i + 1}</b> <code>{i * 10}–{i * 10 + 10} s</code>
            <span className={`badge ${status}`}>{status}</span>
          </div>
        );
      })}
      <div className="clip-card clip-after">
        <b>Aftermath</b> <code>hours later</code>
        <span className="badge unscored">illustrative</span>
      </div>
    </div>
  );
}

function DistanceChart({ result, buffer, currentT }: { result: SimResult; buffer: number; currentT: number }) {
  const W = 600, H = 150, P = 30;
  const tl = result.timeline;
  const dMax = Math.max(buffer * 1.3, ...tl.map((r) => r.visitor_distance_m));
  const x = (t: number) => P + (t / result.sim_seconds) * (W - P - 10);
  const y = (d: number) => H - 20 - (Math.min(d, dMax) / dMax) * (H - 34);
  const inside = tl.filter((r) => r.visitor_distance_m < buffer && r.behavior !== "left_scene");
  return (
    <div className="sticker chart-card">
      <div className="chart-head">
        <span className="eyebrow">Distance to the animal (simulation)</span>
        <code className="danger">— — legal line {buffer} m</code>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Visitor distance over ${result.sim_seconds} seconds against the ${buffer} metre legal line`}>
        {inside.map((r) => (
          <rect key={r.t} x={x(r.t)} y={8} width={(W - P - 10) * (result.dt ?? 0.5) / result.sim_seconds + 0.5} height={H - 28} fill="#A3341C" opacity={0.08} />
        ))}
        <line x1={P} y1={H - 20} x2={W - 10} y2={H - 20} stroke="#D9CBB0" />
        <line x1={P} y1={y(buffer)} x2={W - 10} y2={y(buffer)} stroke="#A3341C" strokeDasharray="6 5" strokeWidth={2} />
        <polyline fill="none" stroke="#1F6F68" strokeWidth={3.5} strokeLinejoin="round" points={tl.map((r) => `${x(r.t)},${y(r.visitor_distance_m)}`).join(" ")} />
        <line x1={x(Math.min(currentT, result.sim_seconds))} y1={6} x2={x(Math.min(currentT, result.sim_seconds))} y2={H - 20} stroke="#17323B" opacity={0.5} />
        <text x={P} y={H - 4}>0 s</text>
        <text x={W - 10} y={H - 4} textAnchor="end">{result.sim_seconds} s</text>
      </svg>
      <Kid>The green line is how far away the person is. Below the red dashes means too close!</Kid>
    </div>
  );
}

function ScriptReveal({ report }: { report: AuditReport }) {
  const s = report.scenario;
  return (
    <details className="sticker reveal">
      <summary>Reveal the hidden script</summary>
      <ol>
        {s.plan.map((a, i) => (
          <li key={i}>
            <code>
              {a.t.toFixed(1)} s · {a.action}
              {a.params?.target_m != null ? ` → ${a.params.target_m} m` : ""}
              {a.params?.speed != null ? ` at ${a.params.speed} m/s` : ""}
            </code>
          </li>
        ))}
      </ol>
      <small className="muted-note">
        {s.has_pup ? "Mother with young · " : "No young · "}
        {s.has_dog ? "visitor brought a dog · " : "no dog · "}
        {s.group_size ? `${s.group_size} friends` : "visitor alone"}. Random odds are a{" "}
        <span className="badge assumption">MODELLING ASSUMPTION</span>.
      </small>
    </details>
  );
}

// ---------------------------------------------------------------------------
// Section 3 · law + behavioural analysis
// ---------------------------------------------------------------------------

export function AnalysisSection({ report, currentT }: { report: AuditReport; currentT: number }) {
  const truth = report.ground_truth;
  const pred = report.prediction;
  return (
    <div className="analysis">
      {report.scores ? (
        <ScoreTiles scores={report.scores} />
      ) : (
        <p className="callout">
          The blind agents did not run ({report.reason ?? report.status}). The ground truth below is
          still exact — it comes from the simulation, not the video.
        </p>
      )}

      <div className="verdict-row">
        <Verdict title="Blind agents concluded" compliance={pred?.compliance} scores={report.scores} side="pred" />
        <Verdict title="Ground truth (simulation)" compliance={truth.compliance} scores={report.scores} side="truth" />
        <Fines compliance={truth.compliance} />
      </div>

      <div className="eyebrow">Behavioural analysis — what each blind agent saw</div>
      <div className="agent-row">
        {Object.entries(report.agents).map(([id, a]) => (
          <div key={id} className="sticker agent">
            <h4>{a.label}</h4>
            {a.error ? (
              <p className="error-text">{a.error}</p>
            ) : a.analysis ? (
              <>
                {a.kid_summary && <Kid>{a.kid_summary}</Kid>}
                <Sci>
                  <p>{a.analysis}</p>
                </Sci>
              </>
            ) : (
              <p className="muted-note">not run</p>
            )}
          </div>
        ))}
      </div>

      <div className="eyebrow">Frame by frame — agents vs ground truth</div>
      <TrackTable truth={truth.track} pred={pred?.track} currentT={currentT} />

      <div className="rules-row">
        <div className="sticker sourced-box">
          <div className="eyebrow ok">Sourced — law &amp; agency guidance</div>
          <ul>
            <li>
              Stay ≥ {truth.compliance.rule_applied.min_distance_m} m —{" "}
              {truth.compliance.rule_applied.source}{" "}
              <span className={`badge ${truth.compliance.rule_applied.provenance === "sourced" ? "sourced" : "assumption"}`}>
                {truth.compliance.rule_applied.provenance === "sourced" ? "SOURCED" : "MODELLING ASSUMPTION"}
              </span>
            </li>
            <li>Strict rule: any moment inside the distance is a breach; touching, feeding and a dog at the animal always are.</li>
            {truth.compliance.penalties.filter((p) => p.source).map((p) => (
              <li key={p.label}>{p.source}</li>
            ))}
          </ul>
        </div>
        <div className="sticker assumption-box">
          <div className="eyebrow warn">Modelling assumptions — no legal or biological authority</div>
          <ul>
            {Object.entries(report.assumptions).map(([k, v]) => (
              <li key={k}>
                <code>{k} = {String(v.value)}</code> <small>{v.note}</small>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <p className="muted-note">{report.disclaimer}</p>
    </div>
  );
}

function ScoreTiles({ scores }: { scores: AuditScores }) {
  const tiles: [string, string, number | null, string][] = [
    ["Overall agreement", pct(scores.overall), scores.overall, "How often the robot detectives were right"],
    ["Human action", pct(scores.action_accuracy), scores.action_accuracy, "Did they spot what the person did?"],
    ["Animal behaviour", pct(scores.behavior_accuracy), scores.behavior_accuracy, "Did they read the animal's mood?"],
    ["Distance ±50%", pct(scores.distance_within_tolerance), scores.distance_within_tolerance, "Did they guess how far away?"],
    ["Violations (F1)", pct(scores.violation_f1), scores.violation_f1, "Did they catch the rule-breaking?"],
  ];
  return (
    <div className="score-row">
      {tiles.map(([label, value, v, kid]) => (
        <div key={label} className={`score ${v == null ? "" : v >= 0.8 ? "good" : v >= 0.5 ? "mid" : "low"}`}>
          <div className="score-value">{value}</div>
          <div className="score-label">{label}</div>
          <Kid>{kid}</Kid>
        </div>
      ))}
      {scores.distance_mae_m != null && (
        <Sci>
          <small className="muted-note">Mean distance error {scores.distance_mae_m} m.</small>
        </Sci>
      )}
    </div>
  );
}

function Verdict({ title, compliance, scores, side }: {
  title: string;
  compliance?: AuditCompliance;
  scores: AuditScores | null;
  side: "pred" | "truth";
}) {
  if (!compliance)
    return (
      <div className="sticker verdict">
        <div className="eyebrow">{title}</div>
        <p className="muted-note">No agent verdict.</p>
      </div>
    );
  const sev = SEVERITY[compliance.severity] ?? { label: compliance.severity, kid: "", tone: "warn" };
  return (
    <div className="sticker verdict">
      <div className="eyebrow">{title}</div>
      <div className={`verdict-label tone-${sev.tone}`}>{sev.label}</div>
      <Kid>{sev.kid}</Kid>
      <Sci>
        <p>{compliance.outcome}</p>
      </Sci>
      {compliance.violations.length > 0 && (
        <ul className="violations">
          {compliance.violations.map((v, i) => (
            <li key={i}>
              {v.label} · <code>{v.t_start}–{v.t_end} s</code>
            </li>
          ))}
        </ul>
      )}
      <small className="muted-note">
        closest {meters(compliance.closest_approach_m)} · animal {compliance.animal_reacted ? "reacted" : "did not react"}
      </small>
      {scores && side === "pred" &&
        scores.missed_violations.map((v, i) => (
          <p key={`m${i}`} className="miss">Missed: {v.label} · {v.t_start}–{v.t_end} s</p>
        ))}
      {scores && side === "pred" &&
        scores.false_alarms.map((v, i) => (
          <p key={`f${i}`} className="miss">False alarm: {v.label} · {v.t_start}–{v.t_end} s</p>
        ))}
      {scores && side === "truth" && (
        <p className={scores.verdict_match ? "match" : "miss"}>
          {scores.verdict_match ? "Verdicts match" : "Verdicts differ"}
        </p>
      )}
    </div>
  );
}

function Fines({ compliance }: { compliance: AuditCompliance }) {
  const ps: Penalty[] = compliance.penalties;
  return (
    <div className="sticker fines">
      <div className="eyebrow">Potential fine · immediate exposure</div>
      {compliance.severity === "none" ? (
        <p>No fine — the visitor stayed within the rules.</p>
      ) : ps.length === 0 ? (
        <p>No fine at this level — a warning is the likely outcome.</p>
      ) : (
        ps.map((p, i) => (
          <div key={i} className="fine">
            <div className="fine-value">
              {p.max_usd != null ? `up to ${usd(p.max_usd)}` : "No sourced amount"}
              {p.per && <span> per {p.per}</span>}
            </div>
            <small>
              {p.label} {p.source && <span className="badge sourced">SOURCED</span>}
            </small>
            <Sci>{p.note && <small className="muted-note">{p.note}</small>}</Sci>
          </div>
        ))
      )}
      <Kid>Fines are the most a court could charge — real cases are decided by people.</Kid>
    </div>
  );
}

function TrackTable({ truth, pred, currentT }: { truth: AuditSample[]; pred?: AuditSample[]; currentT: number }) {
  const dist = (v?: number | null) => (v == null ? "—" : `${v.toFixed(1)} m`);
  const tol = (p?: number | null, t?: number | null) =>
    p == null || t == null ? p == t : Math.abs(p - t) <= 0.5 * Math.max(t, 1);
  return (
    <div className="table-scroll">
      <table className="track">
        <thead>
          <tr>
            <th scope="col">Time</th>
            <th scope="col">Human action · agent / truth</th>
            <th scope="col">Animal behaviour · agent / truth</th>
            <th scope="col">Distance · agent / truth</th>
            <th scope="col">Agree?</th>
          </tr>
        </thead>
        <tbody>
          {truth.map((t, i) => {
            const p = pred?.[i];
            const okA = !p || p.action === t.action;
            const okB = !p || p.behavior === t.behavior;
            const okD = !p || tol(p.distance_m, t.distance_m);
            const ok = okA && okB && okD;
            return (
              <tr key={t.t} className={Math.abs(currentT - t.t) <= 1 ? "playing" : ""}>
                <th scope="row"><code>{t.t} s</code></th>
                <td className={okA ? "" : "bad"}>{p?.action ?? "—"} / {t.action}</td>
                <td className={okB ? "" : "bad"}>{p?.behavior ?? "—"} / {t.behavior}</td>
                <td className={okD ? "" : "bad"}><code>{dist(p?.distance_m)} / {dist(t.distance_m)}</code></td>
                <td className={ok ? "good" : "bad"}>{!p ? "—" : ok ? "yes" : "differs"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
